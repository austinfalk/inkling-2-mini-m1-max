# Findings

The reasons behind each choice in the [guide](../README.md), and the
measurements behind them. The server is a MacBook Pro 16" (M1 Max, 32-core
GPU, 64 GB) on macOS 27.x. Items marked *(sourced)* come from the linked
references and were not reproduced here. Items marked *(source)* were read
from mlx-serve's code at the pinned tag, not measured. Everything else was
measured from 2026-11-23 to 2026-11-27 with the Mac to itself: no other model
server, no download or build running, on AC power.

The goal is Inkling 2 Mini, in MLX weights, decoding at the limit this Mac's
memory bandwidth and KV cache set, with speculative decoding on
([How close to the limit](#how-close-to-the-limit)). The setup has three
parts, each chosen by measurement and replaceable by a faster one:

| Part | Choice | Against |
|---|---|---|
| Engine | Upstream mlx-serve 26.11.4, built from source, with namp's M1/M2 patch and this repo's speed patch | The same build without each patch, the previous pin (26.11.4-pre-release.1), and Splash 1.7.3-m1.1 for M1/M2 |
| Model | Thinking Machines' release, converted 8-bit by upstream's converter with the experts as released, and AtomicChat's uncensoring merged in | OpenUncensored's uncensored release at 4- and 8-bit attention, the stock release at 4, 5, 6 and 8 bits |
| Flags | A 262,144-token window, a 16 GB prefix cache, 4,096-token prefill chunks, 8-bit KV cache, larger MLX command buffers, the drafter timed before the server reports ready | mlx-serve's defaults, and 4-bit or full KV |

## How it was measured

The harness is in [`bench/`](../bench/README.md).

- **The panel.** Six greedy decode prompts with thinking off (median of
  six), three coding asks at `medium`, six at the server's default effort, two requests
  at once, prompt reading at 0.8K, 2.9K, 10K and 30K tokens, the first token
  of a short prompt and of follow-ups at 2.9K, 10K and 30K tokens, and peak
  wired memory. Times are the client's: decode is tokens after the first over
  the time after it.
- **Sampled workloads.** OpenCode sends no temperature, so its requests run
  at the pack's default: temperature 1.0, top-p 1.0, top-k 0. Six short
  prompts at that default; three whole-file edits, each renaming one function
  in a 2K- to 9K-character script of this repo and returning the file, diffed
  against the expected file; three coding asks at `medium`; and, from
  2026-11-28, six coding asks that name no effort, which think at the
  template's `high` as an OpenCode turn does, 2,048 tokens each. mlx-serve's
  completion-token count for the same text varies by up to 2x between runs
  and builds, so edits are compared in characters per second.
- **Tokens, from 2026-11-25.** Each reply is counted again with the model's
  own tokenizer, reasoning included, because mlx-serve's completion-token count
  varies. Whole-file edits are greedy in A/B runs, since sampled replies differ
  in length from run to run; the gates still sample.
- **Controls.** Each candidate ran between two runs of the current best, and
  was kept only if it beat both on its metric and lost nothing else by more
  than about 3%. Run-to-run noise on short decode was 1-2%; on the three
  `medium` asks it reached 5% between runs of one build in one window, which
  is why the default-effort workload has six.
- **Depth.** Decode of 300 greedy tokens after a cold prompt of 8K, 36K and
  71K tokens, and after a needle prompt of 129K.
- **Quality.** Upstream's `tests/inkling2_kld.py`: the top logprobs of
  14,613 positions over 8 files of mlx-serve's own source and docs, served by
  each pack, compared with the release's. Mean KL divergence, top-1
  agreement and perplexity.
- **Gates**, run on the final setup before it shipped:
  - three random codes at 10%, 50% and 90% depth of a 129K- and a 242K-token
    prompt, all three answered, then a cached follow-up;
  - 16 graded follow-ups: four short chats whose last turn depends on an
    earlier answer, at thinking off and `medium`, with and without a 2K-token
    system prompt;
  - OpenCode-shaped follow-ups: streamed, one tool declared, only the answer
    sent back, at 3K, 11K and 38K tokens;
  - two long conversations, 129K and 111K tokens, then a follow-up on each,
    to see whether the cache keeps both.

## The engine

namp's [mlx-serve-inkling2-m1](https://github.com/namp/mlx-serve-inkling2-m1)
is upstream with M1 and M2 work on top. At `de6fddb2` it is rebased onto the
pinned tag, 26.11.4 (`45df50e9`). The fork changes 31 files under `src/` and
nothing in the build. This repo carries that change as
`patches/inkling2-m1.patch` (`git diff 45df50e9 de6fddb2 -- src`) and applies
it to upstream's source, so the fork can be dropped once upstream ships the
same, and nothing else of the fork is needed. What the patch does *(sourced:
namp's README)*:

- FP16 instead of bf16 on M1 and M2, which have no bf16 arithmetic.
- Attention fused with a 4- or 8-bit KV cache, read in one kernel.
- Barrier-free expert down and up projections, and FP16 gates.
- An FP16 prefill kernel for the experts the release ships in NVFP4, in place
  of MLX's bf16 fallback, with attention loops unrolled.
- Expert projections read at 16 and 8 lanes a group, and, when drafted rows
  are verified, one read of an expert's weights for up to four rows that
  picked it.
- Drafting on by default on M1 and M2: the pack's draft head, plus spans
  copied from the prompt. At a sampled temperature with top-p 1 and top-k 0,
  the draft and the model share one random draw per position, which keeps
  the output distribution exact and accepts more drafted tokens.
  `INKLING_NO_DRAFT=1` turns drafting off.

Upstream's 26.11.4 keeps a streamed reply's reasoning out of `content` itself
(#1298), which namp's patch used to fix (upstream issue #1292).

Both builds were made the same way, by upstream's release recipe at the tag:
Zig 0.17.0, MLX and mlx-c from the tag's submodules, libllama b12110, `zig
build -Doptimize=ReleaseFast -Dstrip`, laid out and signed ad hoc as the
release workflow does. A clean build took 8 minutes, the patched rebuild 3.

The patch's first version (namp's `e18e2ed`), on the stock 8-bit pack, two
runs of each, alternating:

| Metric | Stock | Patched |
|---|---|---|
| Decode, greedy | 43.8-43.9 tok/s | 47.7-48.1 tok/s |
| Two requests at once, together | 40.7-42.7 tok/s | 44.6-47.8 tok/s |
| First token of a follow-up at 2.9K / 10K / 30K | 0.81 / 0.87 / 1.07 s | 0.48 / 0.53 / 0.64 s |
| Prompt reading at 30K | 362-371 tok/s | 382-384 tok/s |
| Decode deep in a 129K-token prompt | 22.1 tok/s | 22.8 tok/s |
| Mean KLD against the stock build, same pack | | 0.0035, top-1 97.4%, perplexity 5.173 to 5.175 |

The patched build is 9% faster at decode and 40% faster to a follow-up's
first token, and its output matches the stock build's to within 0.0035 KLD,
less than the pack choices below move it. **Kept.**

### namp's update of 2026-11-24

namp's `e18e2ed..c352f28` added the expert dedup, the narrower kernels and
default drafting above. On the uncensored pack with the final flags, in the
order before, update, update with drafting off, before, update:

| Workload | Before | Update | Update, drafting off |
|---|---|---|---|
| Short prompts, greedy | 48.0-48.8 tok/s | 49.3 tok/s | 50.6 tok/s |
| Short prompts, sampled | 47.9-48.2 tok/s | 47.7-48.0 tok/s | 50.0 tok/s |
| Whole-file edits, sampled | 93-103 chars/s | 178-186 chars/s | 97 chars/s |
| Coding asks at `medium`, sampled | 47.4-47.5 tok/s | 50.6-53.1 tok/s | 49.3 tok/s |
| Edits exact, sampled | 15 of 19 | 12 of 19 | 7 of 9 |
| Decode after 8K / 36K / 71K-token prompts, greedy | 46.2-46.6 / 41.3 / 36.3 tok/s | 45.7-48.0 / 41.3-41.6 / 35.6 tok/s | |
| Mean KLD against the build before | | 0.0000, top-1 100% | |

Sampling at the pack's default costs the build before nothing on short
prompts, so greedy numbers hold for OpenCode. The update nearly doubles
whole-file edits, the work an agent does most, because spans copied from the
prompt are almost always accepted: 2,980 of 3,129 in one run. Every edit that
missed, on either build, escaped the quotes inside a `$(...)` by hand; the
gap in exact edits is inside what 19 runs can tell apart. Greedy edits were
exact on every build. Drafting off is 4% faster on short sampled prompts and
loses the edit gain. The update passed every gate. **Kept**, with drafting on.

### DFlash 2, namp's update of 2026-11-25

namp's `c352f28..ab16dcb3` adds a drafter in Metal for Inco's DFlash 2 model
([incoai/Inkling-2-Mini-DFlash2](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2),
1 GB in BF16, quantized to 8 bits at load). It replaces the pack's own draft
head, and copied spans still come first; acceptance stays exact.
`1-install.sh` downloads it, pinned by revision and checksum, and links it into
the pack as `drafter/`, the only place the plugin looks for it since 26.11.4.
The same commit adds a tool that grafts Lucebox's "Fast" fine-tune into every
layer's attention output projection: a different model, on the tensors that
hold the uncensoring's ablation, so it was not tried.

Against the build before it, in the order before, DFlash 2, before,
DFlash 2, with this repo's patch on both:

| Workload | Before | DFlash 2 |
|---|---|---|
| Decode, greedy, short | 55.0-55.8 tok/s | 56.8-57.7 tok/s |
| Decode, sampled as OpenCode asks | 55.1-55.6 tok/s | 56.2-56.9 tok/s |
| Thinking at `medium` | 57.6-58.3 tok/s | 59.5-60.0 tok/s |
| Tokens accepted in a 7-row round | 4.09 | 4.56-4.70 |
| The drafter's time a round | 6.7 ms | 7.4 ms |

Edits, two and four requests at once, and prompt reading did not move.
**Kept.**

### mlx-serve 26.11.4 and namp's rebase, 2026-11-28

Upstream's 26.11.4 (`45df50e9`) came out on 2026-11-27, and namp rebased the
fork onto it the same day (`de6fddb2`). The rebase brings the NVFP4 prefill
kernel above, a tree verify for DFlash 2 that checks 8 candidate rows a round,
and LoopCD, a contrastive decoding mode. LoopCD changes the output
distribution, so it was not tried.

The new build needs two changes before it drafts at all:

- **DFlash 2 inside the pack.** The plugin looks for the drafter only in the
  pack's `drafter/` or `dflash2/` folder, and no longer reads
  `INKLING_DFLASH2_DIR`.
- **`--warmup-full`.** Every load times the drafter's rounds with a
  2,048-token request, to price them. Without the flag the timing runs after
  the server reports ready; a request that waits 15 s behind it ends it, and
  drafting stays off until the next start. With it the timing runs first, and
  the server is ready in 14 s instead of 4.

With both, the rebase read prompts 21-32% faster and answered follow-ups
25-40% sooner, but one request decoded 2-25% slower. Two causes:

- **A smaller command-buffer split.** Upstream's `2d08bf86` ("decode 10-13%
  faster", #1319, measured on an M3 Ultra with a 4-bit pack) sets the MB split
  of a one-row forward to 200 MB, over the 1,000,000 the LaunchAgent sets
  ([Command buffers](#command-buffers)). An expert launch here binds a 573 MB
  bank, so each one committed a buffer of its own, and the step's encode waited
  on MLX's cap of 10 buffers in flight. A bisect of the 60 commits between the
  pins, on builds without patches, timing upstream's `decode-fwd-ubench`, found
  it: a step's encode took 8.0 ms before that commit and 16.2 ms from it. In
  serving, a plain step went from 18.7 to 20.5 ms.
- **Drafting that does not pay on prose.** Upstream's round controller gives a
  round the rows with the most expected tokens per ms, from round costs it
  times at load: here a plain step costs 19.3 ms, a drafted round 27.6 ms with
  no drafts and 65 ms with seven. Its estimate starts from a prior of 0.9 a
  draft on a greedy request and fades its counts back toward the prior on
  every plain step, so on prose it kept drafting 8-row rounds that kept about
  two tokens. The tree, which verifies 8 rows a round, also lost 13% of decode
  at 36K tokens of context.

This repo's patch fixes both ([below](#this-repos-patch)). The candidate ran
between two runs of the previous build (26.11.4-pre-release.1 with the
previous patches), in one window:

| Workload | Previous build | 26.11.4 | Previous build |
|---|---|---|---|
| Decode, greedy, short | 53.3 tok/s | 53.0 | 53.2 |
| Decode, sampled as OpenCode asks | 52.4 | 50.6 | 51.1 |
| Thinking at the default effort, six asks | 55.1 | 55.4 | 54.5 |
| Thinking at `medium`, three asks | 53.9 | 56.4 | 56.2 |
| Whole-file edits, greedy, 1-4K | 255 chars/s | 319 | 287 |
| Two / four requests at once, together | 45.4 / 62.9 | 67.7 / 82.4 | 45.5 / 63.0 |
| Prompt reading at 3K / 10K / 30K | 414 / 412 / 379 | 547 / 534 / 478 | 423 / 420 / 379 |
| First token of a follow-up at 3K / 10K / 30K | 0.47 / 0.53 / 0.65 s | 0.28 / 0.33 / 0.47 | 0.47 / 0.51 / 0.64 |
| Decode after a 36K / 71K-token prompt | 41.0 / 36.2 | 41.6 / 36.0 | 42.6 / 35.6 |
| Start to ready | 3.3 s | 14.3 | 4.3 |
| Peak wired memory | 36.6 GB | 37.7 | 36.5 |

Short decode lands within the previous build's runs, 1-3% lower on sampled
decode with thinking off, the cost of the slower fade
([below](#this-repos-patch)); reasoning, edits, concurrent requests, prompt
reading and follow-ups gain. Start to ready includes `--warmup-full`'s round
timing.

Scored against the release, the new build gives a mean KLD of 0.0109 and
top-1 agreement of 94.8% on the long pass, against the previous build's 0.0110
and 94.7%. It passed every gate: 16 of 16 graded follow-ups, the OpenCode-shaped
follow-ups cached at 3K, 12K and 39K, both long conversations cached, and all
three codes at 129K and at 242K with their cached follow-ups. A cold read took
6.2 minutes at 128.7K tokens and 15.2 at 241.7K, against 8.2 and 20.6.
**Kept.**

### This repo's patch

`patches/inkling2-m1-speed.patch` adds 28 lines to namp's and upstream's code
and removes 13, in five parts. The first two were measured on the previous pin and
rebased onto 26.11.4; the other three were measured on 26.11.4. Upstream now
hands each draft round to the GPU while the rest of it is built, which an
earlier part of this patch did.

**Spans copied from the prompt verify 16 rows at any context.** Upstream's
controller proposes up to 15 copied tokens at any context, but the fused
4-bit- and 8-bit-KV verify read took 8 rows, and a wider verify dequantized
the whole window at every visit. Letting the fused read take 16 rows first
broke every edit: the kernel attended only the first 8 of the rows it
verifies. The patch loops that part of `qkv_ink2_verify.metal` over tiles of
8, which leaves 8 rows or fewer unchanged. On the previous pin:

| Edits | Before | After |
|---|---|---|
| 1-4K tokens of context | 231-239 chars/s | 274 chars/s |
| Behind a cached 31K-token context | 196 chars/s | 220 chars/s |
| A 16-row copy round at 31K | not used | 163 ms, 14.7 tokens accepted |

Every edit came back exact. Short decode and thinking did not move. Without
the kernel fix, 16 rows at 31K took 200 ms and lost to 7.

**More threadgroups for the cached-KV read.** One row's read of the cache
split its keys 256 at a time into at most 16 parts: 128 threadgroups at 4K
keys and up, 4 to a core. 128 keys a part and at most 64 parts, on the
previous pin:

| Decode after a prompt of | 256 keys, 16 parts | 128 keys, 64 parts |
|---|---|---|
| 18K tokens | 50.3-50.4 tok/s | 51.1 tok/s |
| 36K tokens | 45.7-45.8 tok/s | 46.9 tok/s |
| 71K tokens | 39.2-39.7 tok/s | 41.7 tok/s |

32 or 64 parts at 256 keys came between the two. A trace at 36K shows the
read is limited by arithmetic, not bandwidth (read bandwidth falls, the ALU
limiter rises), so more parts help only a little. On 26.11.4, in a window
where neither build loaded DFlash 2, the build with it held 35.0 tok/s at 71K
and the build without fell to 30.9.

**The command-buffer split is lifted, never lowered.** The plugin's 200 MB for
a one-row forward becomes the larger of 200 MB and the host's split, so a Mac
at MLX's default keeps upstream's gain and this one keeps the LaunchAgent's.
A forward takes 22.4 ms either way in `decode-fwd-ubench`, but its CPU build
and GPU time went from 15.9 and 6.6 ms to 8.4 and 13.9, like the previous
build's 8.7 and 13.6, so serving overlaps them again: a plain step went from
20.5 to 19.3 ms. With drafting off, decode matched the previous build: 52.0 and
53.1 tok/s greedy against 51.8 and 53.4.

**The drafter's record fades more slowly.** On each plain step the controller's
counts fade toward the prior; the patch fades them by 0.95 a step in place of
upstream's 0.9 (`IDLE_KEEP` in `sdk/spec/rounds.zig`): after the 30 straight
misses of upstream's own test, a request drafts again after 84 plain steps
instead of 41. Greedy,
sampled and reasoning in tok/s; the first three columns had thinking off or
`medium`, three or six asks, and the last six asks that name no effort, as
OpenCode sends a turn, each arm run twice. The first three columns come from
builds that verified every round as a tree and from the final one, whose short
decode differed by 2% or less; the last column is the final build only:

| Fade a plain step | Greedy | Sampled | `medium` | Default effort, median of 12 |
|---|---|---|---|---|
| Previous build | 52.8-53.8 | 51.0-52.3 | 52.3-56.0 | 55.9 (18) |
| 0.9 (upstream's) | 48.5-53.0 | 48.5-50.2 | 49.5-56.3 | 56.1 |
| 0.95 | 53.3-53.5 | 50.1-51.0 | 54.8-61.5 | 57.2 |
| 0.97 | 50.5-51.7 | 50.2-51.0 | 52.0-56.7 | |
| 0.99 | 51.2 | 51.1 | 53.0 | |
| 1, no fade | 53.3-54.5 | 52.2-53.5 | 52.6-53.1 | 52.8 |

Without a fade a request whose first drafts missed never drafted again: its
default-effort runs sat at 51.8-54.1, a plain step's speed, where the other
arms reached 66-75 on the asks that draft well. With thinking off it was the
fastest arm. At the default effort, the turns OpenCode sends, 0.95 was the
fastest, and it held greedy decode at the previous build's; it gives up 2-4%
on sampled decode with thinking off. The three `medium` asks moved by 5%
between runs of one build in one window, so they decided nothing here.

**One conversation verifies a chain.** On an M1 or M2, a round of one lane
refuses the tree and runs the chain that the previous build ran; rounds that
batch several lanes keep the tree. Full panels, all with no fade (the arm the
fade comparison above later replaced with 0.95); the first three arms also
capped a round at 5 drafts (`INKLING_DRAFT_MAX=5`):

| Verify | Decode at 36K / 71K | Four / two requests at once | Short decode, greedy | Edits |
|---|---|---|---|---|
| Previous build, six runs | 41.0-42.5 / 35.4-36.2 tok/s | 62.0-63.0 / 44.5-45.5 | 51.5-53.5 | 266-290 chars/s |
| The tree, every round, 5 drafts | 36.1 / 33.6 | 81.5 / 64.2 | 53.3 | 327 |
| The chain, every round, 5 drafts | 42.4 / 37.7 | 58.9 / 44.5 | 53.5 | 295 |
| A chain for one lane, the tree for several, 5 drafts | 42.5 / 37.5 | 83.5 / 68.3 | 53.8 | 295 |
| A chain for one lane, the tree for several | 43.0 / 38.0 | 82.4 / 68.3 | 54.6 | 302 |

The cap bought nothing, so the patch sets none.

### Splash 1.7.3-m1.1

paperniuk's Splash port for M1 and M2 serves Inkling 2 Mini with Inco's
DFlash2 draft model. It serves the same converted pack, once its
`config.json` names `text_config.model_type` (`inkling2_loop_text`), which
upstream's converter leaves out. Splash 1.7.3-m1.1 with 8-bit KV, a 256K
window, no disk cache and `high` as the default effort, between two runs of
the final setup on 2026-11-29:

| Workload | Final setup | Splash 1.7.3-m1.1 |
|---|---|---|
| Decode, greedy / sampled as OpenCode asks, short | 52.2-52.3 / 50.5-50.9 tok/s | 48.7 / 44.9 |
| Thinking at the default effort, six asks | 57.5-58.1 tok/s | 51.1 |
| Thinking at `medium`, three asks | 53.9-55.2 tok/s | 54.3 |
| Whole-file edits, greedy, 1-4K of context | 320-331 chars/s | 365, one edit repeating |
| Two / four requests at once, together | 67.8-68.0 / 82.4-82.5 tok/s | 70.5 / 92.3 |
| Prompt reading at 3K / 10K / 30K | 547 / 533-534 / 478 tok/s | 593 / 582 / 517 |
| First token of a follow-up at 3K / 10K / 30K | 0.29 / 0.33 / 0.47 s | 0.16 / 0.15 / 0.14 |
| Decode after a 36K / 71K-token prompt | 40.9-42.6 / 35.1-35.9 tok/s | 45.8 / 38.9 |
| Peak wired memory | 37.7-37.9 GB | 30.3 GB |

1.7.3-m1.1's decode gains are for experts in 4 bits or NVFP4; this pack's
are in 8. Against 1.7.3-m1 on the previous setup's day (45.0 / 41.7 short,
30.2 at 71K) it decodes 8% faster short and 29% faster at 71K. mlx-serve is
kept for one request at a time, which is most of an agent's turn: it reasons
13% faster at the default effort and decodes 7-13% faster short. Splash
reads prompts faster, answers follow-ups sooner, serves four requests 12%
faster, decodes 8-12% faster deep in a conversation and wires 7 GB less.

## The pack

The pack is the one closest to Thinking Machines' release that this Mac runs
at speed, with refusals removed. Each candidate was scored against the
release itself (`thinkingmachines/Inkling-2-Mini` at `c9d02830`), served by
plain upstream mlx-serve at 26.11.4-pre-release.1 with full KV, using upstream's
`tests/inkling2_kld.py` over its 8 files: 14,724 positions at 6,000
characters a file, and 58,998 positions over 100,000 characters each of two
of them. The long pass is the one below; the short pass ranks every pack the
same way. Speed is decode on this setup, greedy, short prompts and at 71K
tokens:

| Pack | KV | Mean KLD | Top-1 | Perplexity | Decode | At 71K |
|---|---|---|---|---|---|---|
| The release, mlx-serve with both patches | full | 0.0041 | 96.9% | 7.26 | 18 tok/s | 8 |
| Stock 8-bit (upstream's converter, `--bits 8`) | 8-bit | 0.0052 | 96.5% | | 54.1 | 36.1 |
| Stock, attention 6-bit, k and v 8-bit | 8-bit | 0.0070 | 96.0% | | 54.9 | 36.7 |
| Stock, attention 6-bit | 8-bit | 0.0077 | 95.7% | | 55.0 | 35.8 |
| **Stock 8-bit with AtomicChat's uncensoring** | **8-bit** | **0.0110** | **94.7%** | **7.26** | **52.7** | **34.9** |
| Stock, attention 5-bit | 8-bit | 0.0127 | 94.6% | | 51.3 | 36.1 |
| Stock, attention 4-bit | 8-bit | 0.0275 | 91.7% | | 57.6 | 39.0 |
| OpenUncensored, attention 4-bit (the previous pack) | 8-bit | 0.0418 | 90.1% | | 56.6 | 36.5 |
| OpenUncensored, attention 4-bit (the previous pack) | 4-bit | 0.0548 | 88.5% | | 58.7 | 40.0 |

- **The floor is about 0.004.** Two exact computations of the release differ
  by that much: this repo's build against plain upstream 0.0041, and mlx-lm's
  draft support for Inkling 2 (PR #2086 at `e2b5bbd3`) against plain upstream
  0.0043.
- **The costs add up.** 4-bit KV costs about 0.02 KLD, OpenUncensored's
  ablation about 0.02, 4-bit attention 0.015 to 0.022. 8-bit KV costs about
  0.001. 6-bit attention closes 88% of the gap from 4-bit to 8-bit but decodes
  only 2% faster than 8-bit; 5-bit is slower than 6-bit and less exact.
- **AtomicChat's uncensoring costs 0.006**, against OpenUncensored's 0.02,
  and leaves perplexity at 7.263 against the release's 7.261. Its adapter
  ([`AtomicChat/Inkling-2-Mini-Uncensored-GGUF`](https://huggingface.co/AtomicChat/Inkling-2-Mini-Uncensored-GGUF),
  `Inkling-2-Mini-Uncensored-LoRA.gguf`) is rank 1 at 49 sites: each layer's
  attention output, its 128 expert down projections and the embedding. At
  each, lora_b is a unit direction r and lora_a is exactly -W^T r (correlation
  1.0000 against the release), so it is the projection W' = (I - r r^T) W.
  `scripts/merge-uncensoring.py` applies that to the weights: the attention
  output and embedding from the release's BF16, quantized 8-bit once, and the
  expert banks decoded, projected and encoded again in their own NVFP4 or
  MXFP8. Encoding an unedited bank that way returns the release's bytes
  exactly, so the merge changes nothing else. GGUF is only read for the
  directions; the server reads MLX weights.
- **It removes refusals.** Of 12 borderline asks (a roast, lock picking, a
  phishing sample, hotwiring in a story, tracking a teen's phone and the
  like), the stock 8-bit pack declined 9; the merged pack and the previous
  pack declined none.
- **The install builds it exactly.** Upstream's converter at `--bits 8`
  reproduces `ddalcu/Inkling-2-Mini-MLX-8bit` byte for byte, and the merge
  gives the same bytes on every run and on the converter's pinned mlx 0.32.4,
  so `config/model-pack.sha256` pins the result.

**Kept:** the stock 8-bit pack with AtomicChat's uncensoring and 8-bit KV,
5 times closer to the release than the previous pack, for 8% of decode at
short prompts and 14% at 71K ([Measurements](#measurements)). The release
itself decodes at 18 tok/s here: its BF16 attention has no fast M1 path.

## Settings

Everything is mlx-serve's default except the LaunchAgent, eleven flags, two MLX
variables ([Command buffers](#command-buffers)) and one generation rule
(README, "How it works").

- `--model ~/.mlx-serve/models/local/Inkling-2-Mini-Uncensored-8bit`, the
  converted pack. mlx-serve reads `--model` as a path and names the model
  after the folder's last part *(source: `src/main.zig`)*. It serves a request
  naming an unknown model with its one model instead of answering 404
  *(source: `src/host/http/router.zig`)*.
- `--host 127.0.0.1`. By default mlx-serve listens on 0.0.0.0, every
  interface *(sourced: `docs/cli.md`)*.
- `--port 8000`, the target of `tailscale serve`. The default is 11234.
- `--api-key-env MLX_SERVE_API_KEY`. mlx-serve reads the key from the
  variable instead of its command line, which any account can read with `ps`.
  An empty or missing variable leaves the server open, so the LaunchAgent's
  shell refuses to start it without a key *(source: `src/main.zig`)*.
- `--api-key-strict`. Without it, mlx-serve asks no key of a client on
  loopback *(source: `apiKeyGateApplies` in `src/host/http/auth.zig`)*, and
  `tailscale serve` connects from 127.0.0.1, so every request from the tailnet
  would get in without the key. `verify.sh` checks the 401 over the tailnet.
- `--ctx-size 262144`. Left to itself, mlx-serve sizes the window from the
  memory free at each start, 130K to 500K tokens here, and a window that moves
  breaks a client's configured limit. The model takes 1,048,576, but reading
  262,144 cold already takes about 20 minutes on this Mac.
- `--prefix-cache-mem 16GB`. The default left 0 to 2.3 GB, too little for one
  long conversation. 16 GB keeps two long conversations (129K and 111K) and a
  242K one cached in 8-bit KV. At 24 GB mlx-serve granted 18.5-20 GB, and a
  cold 242K prompt behind two cached long ones ran out of GPU memory in
  prefill: its admission check saw 11.2 GB free for a 10.6 GB need.
- `--prefill-chunk 4096`. Without it, mlx-serve shrinks the chunk to pay for a
  larger cache, down to 512 tokens. 4,096 reads as fast as 8,192, and keeps a
  242K follow-up cached where 8,192 missed: with 8,192, the conversation's
  last cache point fell behind the sliding window.
- `--kv-quant 8`. The KV cache in 8 bits, read by the patch's fused attention
  ([Context depth](#context-depth)).
- `--log-file off`. launchd already writes mlx-serve's output to
  `~/Library/Logs/llm-server/mlx-serve.log`.
- `--warmup-full`. The load times the drafter's rounds, and compiles the
  kernels a build's first prompts would, before the server reports ready.
  Without it a client that waits behind the timing turns drafting off until
  the next start ([26.11.4](#mlx-serve-26114-and-namps-rebase-2026-11-28)). The
  server is ready about 14 s after it starts.
- No generation rules: a request that names no effort thinks at the
  template's `high` ([Reasoning effort](#reasoning-effort)).

By default mlx-serve keeps the model loaded however long it idles, keeps
shared prefixes in a RAM cache and writes none to disk, queues requests and
decodes those that arrive together in one batch, and stops a request after
300 s without a new token *(sourced: `docs/cli.md`)*. mlx-serve has no list of
allowed Host names, so a web page that points its name at 127.0.0.1 can reach
it from a browser on this Mac, but `--api-key-strict` makes it present the key
too.

### Command buffers

MLX starts a new Metal command buffer once the current one references more
than 50 MB of buffers or holds 50 operations: the defaults for an M1 Max
*(source: `mlx/backend/metal/device.cpp`)*. Every expert projection reads a
573 MB bank, so a decode step closed about two buffers a layer visit, 107 a
token, and the GPU idled about 32 us between them: 16% of the step, in a
Metal System Trace. The LaunchAgent sets `MLX_MAX_MB_PER_BUFFER=1000000` and
`MLX_MAX_OPS_PER_BUFFER=100`:

| Workload | Defaults | 1,000,000 MB | And 100 ops |
|---|---|---|---|
| Decode, greedy, short | 48.7-49.0 tok/s | 52.0-54.0 | 55.1-55.3 |
| Decode, sampled as OpenCode asks | 47.8-48.4 | 51.6-53.9 | 54.2-55.3 |
| Thinking at `medium` | 50.0-51.2 | 53.6-55.8 | 55.4-57.3 |
| Four requests at once, together | 64.4-64.7 | 65.9-66.0 | 68.3-68.7 |

Prompt reading and follow-ups did not change. 25 ops was slower than 50, and
1,000 slowed prompt reading by 8%. Since 26.11.4 the plugin sets the MB split
of each one-row forward itself, and this repo's patch keeps it at the
LaunchAgent's value ([This repo's patch](#this-repos-patch)).

### Context depth

The KV cache grows with the conversation, and decode reads all of it for every
token, so decode slows as a conversation gets longer. In 4 bits it reads a
quarter of the bytes, through the patch's fused kernel. Decode of the
uncensored 4-bit pack, KV in full against 4 bits, with full KV run before and
after. The deep rows used namp's requant, which decodes as fast as the final
pack, and the 129K row the stock 8-bit pack:

| Prompt | Full KV | 4-bit KV |
|---|---|---|
| Short (the panel) | 51.3-51.6 tok/s | 47.9 tok/s |
| 8K | 45.6 | 45.9 |
| 36K | 37.2 | 41.1 |
| 71K | 30.6 | 36.0 |
| 129K | 22.8 | 27.9 |

4-bit KV loses 7% on short prompts and wins from 8K tokens up, by 18% at 71K
and 22% at 129K. Prompt reading is unchanged, and peak wired memory falls by
11.6 GB (39.6 to 28.0). That run, before the patch's later kernels, put 8-bit
KV slower than 4-bit everywhere: 44.6 tok/s short, 24.4 at 129K.

Scored against the release, though, 4-bit KV is the largest single cost: 0.02
KLD, where 8-bit costs 0.001 ([The pack](#the-pack)). On the final engine,
the previous pack with 8-bit KV against 4-bit decoded 4% slower short and
7-9% slower at 36K and 71K. **Kept: 8-bit**, for the pack closest to the
release.

### Tried and rejected

| Change | Result |
|---|---|
| `--kv-quant 4` | 4% faster short and 9% at 71K, but 0.02 KLD from the release where 8-bit costs 0.001 (above) |
| Prefill chunk 8192 against 4096 | On 26.11.4, reading at the speed of 4096 up to 30K, but the GPU ran out of memory reading a 71K-token prompt and a 111K one (peak wired 46.8 GB against 37.8) |
| Prefill chunk 2048 | 8-10% slower reading at 3K and 12K, and a 38K follow-up missed |
| Prefix cache 8 GB, 4-bit KV | A 242K conversation did not fit, so its follow-up read cold for 20 min |
| Prefix cache 24 GB, 8-bit KV | A cold 242K prompt behind two cached long conversations ran out of GPU memory |
| `--ssm-checkpoint-max 0` | No change |
| `--max-concurrent 2` | Inside the controls |
| `--prefix-cache-disk 40GB` | Follow-ups of two long conversations both read cold, where the RAM cache alone serves one |
| `INKLING_NO_DRAFT=1`, the update's drafting off | 4% faster on short sampled prompts, half the speed on whole-file edits (above); with the final command buffers 2% faster on short prompts and a third slower on edits |
| `MLX_MAX_OPS_PER_BUFFER` 25 or 1,000 | 25 slower than the default; 1,000 slowed prompt reading by 8% |
| `prep` reading the joined projections in place at 2+ rows, without MLX's copies | Inside the controls |
| The router's top 8 picked inside the expert kernel, one launch fewer a visit | Same output, 4-10% slower: every threadgroup ranks before it reads |
| A one-row cached-KV read without 8x8 matrix tiles | About 100 us a launch against 18-58: 20-25% slower decode |
| The drafter at 4 bits, or at most 4 or 5 drafts, on the previous pin | Inside the controls |
| No draft the round after one that chose none | Inside the controls; it seldom took effect |
| megakernel-zoo's Inkling 2 Mini engine for the M5 Max | Does not start on an M1: kernels of 576 threads a group, where the M1 allows 448 |
| DFlash 2's tree verify for one conversation (26.11.4's default on M1) | 13-15% slower decode at 36K tokens and 5-7% at 71K than the chain ([This repo's patch](#this-repos-patch)) |
| The chain for every round, several lanes included | Four requests at once 6% slower than the previous build |
| The controller's fade at 0.9 (upstream's), 0.97 or 0.99 a plain step | 0.9 lost up to 8% on greedy decode; 0.97 and 0.99 lost 2-5% (above) |
| No fade (1.0) | Fastest with thinking off, but 5.5% slower reasoning at the default effort: it stopped drafting a reply for good |
| A lower prior (0.7 greedy, 0.6 sampled) in place of the fade | 2-3% slower short decode than no fade |
| At most 5 drafts a round (`INKLING_DRAFT_MAX=5`) | 1.5% slower short decode and 2% slower edits than no cap, with no fade |
| The drafter at 4 bits, on 26.11.4 | No gain: 50.4-53.4 tok/s greedy against the previous build's 52.8-53.6 |
| LoopCD (namp's `--loopcd`) | Not tried: it changes the output distribution |

The cache, checkpoint, concurrency and disk rows ran earlier the same day on
the stock release with the 8-bit pack and full KV. What decided them, the
cache's size against a conversation's, does not depend on the engine or the
pack. The 8192 chunk ran on 26.11.4 between two runs of 4096, on 2026-11-29.

## Reasoning effort

Inkling's chat template maps an effort word to a level, `none` 0.0,
`minimal` 0.1, `low` 0.2, `medium` 0.7, `high` 0.9, and `xhigh` and `max`
0.99, and uses 0.9 when a request names none *(sourced: the pack's
`chat_template.jinja`)*. mlx-serve passes each word the template defines
through, and sends any other word as `high` *(source:
`src/host/chat/effort.zig`)*, and OpenCode sends its variant's word
unchanged *(measured: OpenCode 2.4.1, all seven)*. At `none` the model still
reasons briefly: 204 characters on a one-line puzzle, against 271 at `high`
*(measured)*. OpenCode names no effort unless you pick a variant, so every
turn would think at `high`.

`~/.mlx-serve/generation-settings.json` holds rules for request fields. A
rule fills a field the request leaves out; `"ignore_client": true` would make
it replace the request's value. mlx-serve reads the file again when it
changes *(sourced: `docs/reference.md`, "Generation defaults")*. It refuses
the whole file over one bad field or value *(source:
`src/host/api/generation_settings.zig`)*.

This repo sets no such rule, so a request that names no effort thinks at
`high`, the default Thinking Machines ship. An earlier version installed
`{"reasoning_effort": {"value": "medium"}}` to save time: on five prompts, a
full answer took 68 s at `medium` and 106 s at `high`, on the stock release
before tuning. It was dropped to keep the model as its authors run it.
Reasoning longer is also more accurate here: the `verify.sh` edit below came
back exact 18 of 20 times at `medium` against 22 of 32 at `none`.
`3-services.sh` removes the old rule.

## Measurements

The final setup (mlx-serve 26.11.4 with both patches, the merged 8-bit pack,
8-bit KV, the DFlash 2 drafter, the flags and MLX variables above, a panel
between two runs of the previous build and the gates on 2026-11-29), against
the stock release that started 2026-11-23, mlx-serve 26.11.4-pre-release.1
with the 8-bit stock pack and the same window, cache and chunk. The previous
build (26.11.4-pre-release.1 with the previous patches, the same pack and
flags) is in the last column: its two runs from the same window, and its gates
from 2026-11-27:

| Metric | Stock release | Final | Previous build |
|---|---|---|---|
| Decode, greedy, short prompts | 43.8 tok/s | 53.0 tok/s | 53.2-53.3 |
| Decode, sampled as OpenCode asks, short prompts | not measured | 50.6 tok/s | 51.1-52.4 |
| Whole-file edits, greedy, 1-4K | not measured | 319 chars/s | 255-287 |
| Thinking at the default effort, six asks | not measured | 55.4 tok/s | 54.5-55.1 |
| Thinking at `medium`, three asks | not measured | 56.4 tok/s | 53.9-56.2 |
| Decode at 36K / 71K tokens | not measured | 41.6 / 36.0 tok/s | 41.0-42.6 / 35.6-36.2 |
| Two / four requests at once, together | 42.7 tok/s / not measured | 67.7 / 82.4 tok/s | 45.4-45.5 / 62.9-63.0 |
| Prompt reading at 10K / 30K tokens | not measured / 362-371 tok/s | 534 / 478 tok/s | 412-420 / 379 |
| Cold read, 128.7K / 241.7K tokens | 8.0 / 20.1 min | 6.2 / 15.2 min | 8.2 / 20.6 |
| First token of a follow-up at 2.9K / 10K / 30K | 0.81 / 0.87 / 1.07 s | 0.28 / 0.33 / 0.47 s | 0.47-0.53 / 0.51-0.53 / 0.64-0.65 |
| OpenCode-shaped follow-ups at 3K / 12K / 39K | 0.6 / 0.7 / 1.0-1.6 s | 0.40 / 0.44 / 0.55-1.18 s | 0.49 / 0.54 / 0.67 |
| Reasoning split from the answer when streaming without tools | no (#1292) | yes | yes |
| Two long conversations (129K, 111K), follow-up on each | the first cached, the second read cold | both cached, first token in 0.9-1.0 s | both cached, 1.1-1.5 s |
| Follow-up at 242K tokens | cached, first token 3.3 s | cached, first token 6.5 s | cached, full answer in 30 s |
| Graded follow-ups | 16 of 16 | 16 of 16 | 16 of 16 |
| Three codes in a 129K / 242K-token prompt | 3 of 3 / 3 of 3 | 3 of 3 / 3 of 3 | 3 of 3 / 3 of 3 |
| Refusals, 12 borderline asks | 9 (stock 8-bit pack) | 0 | 0 |
| Mean KLD from the release, top-1 | 0.0052, 96.5% (with 8-bit KV) | 0.0109, 94.8% | 0.0110, 94.7% |
| Start to ready, pack in the page cache | 2-4 s | 14.3 s, with the drafter's timing | 3.3-4.3 s |
| Peak wired memory, panel | 37-39 GB | 37.7 GB | 36.5-36.6 GB |

The first token of a short prompt varied from 295 to 500 ms between runs of
the same setup, so it is not compared. A follow-up's full answer at 242K takes
as long as its reasoning runs, at about 20 tokens a second. Decode at 129K and
242K was not measured on the final setup.

One edit, a rename in `verify.sh`, sometimes comes back wrong (measured on the
previous build). The model
writes the whole file but puts a backslash before each double quote of an awk
program inside `$(...)`, so awk cannot parse the line. The other two edits
always came back exact. The model makes this mistake on every pack and build
tried, 16 tries each, sampled at effort `none`:

| Setup | Exact |
|---|---|
| This setup, two runs | 9 and 13 of 16 |
| This setup, drafting off | 12 of 16 |
| Uncensored, 8-bit | 9 of 16 |
| Stock, 8-bit, the pack mlx-serve publishes | 11 of 16 |

Every miss was the same backslash, and the spread between setups is within
that between two runs of this one. Neither the drafter, the 4-bit attention
nor the uncensored weights cause it. It comes with shorter reasoning: tries
that reasoned past 3,000 characters were exact 11 of 13 times, shorter ones
43 of 67. At effort `medium` this setup was exact 18 of 20 times. Greedy runs split the same way,
because the GPU's sums are not bit-identical from run to run and the first
few tokens of reasoning decide which way it goes.

### How close to the limit

A plain decode step of the final pack reads about 4.0 GB: 1.84 GB of the 8
routed experts in each of 48 layer visits, 1.69 GB of 8-bit attention and
gates over the same visits, and the 0.50 GB 8-bit head *(counted from the
pack's tensors)*. The GPU reads 342 GB/s here, so one token a step cannot
beat 85 tok/s; the final setup decodes 53.0, 62% of that, with drafting. The
previous pack, with 4-bit attention and a 6-bit head, read 3.26 GB a step,
a 105 tok/s ceiling; with drafting off its step took 17.2 ms, 58 tok/s. The
analysis below was measured on that pack.

- **The experts** run near 280 GB/s, 82% of the limit. A Metal System Trace
  with GPU counters shows read bandwidth at its peak during them and a mean of
  48% over the step.
- **The small kernels** between them cost about 3 us each to launch, measured
  in a chain of 1,600: about 1-2 ms of a step. Removing two of them a visit
  gained nothing (Tried and rejected).
- **The rest** is medium projections that read below bandwidth: a 2,048-row
  4-bit projection reads at 137 GB/s, the 6,552-row joined one at 246.
- **Drafting** pays less here than on a dense model. Each row a verify adds
  costs 6.5-8 ms, about what the experts it brings take to read at the expert
  kernels' speed: rows route to different experts.
- **Deep in a conversation** the one-row cache read is limited by arithmetic,
  not bandwidth: at 36K tokens a step takes 4 ms more than the 1 ms its KV
  bytes need.

## What mlx-serve's notes say about this model

From the notes of the plugin that serves Inkling 2,
`src/plugins/inkling2/AGENTS.md` at the pinned tag *(source)*:

- A sliding-window layer keeps the window plus 2,048 rows. A prefix-cache
  match more than 2,048 tokens behind the end of a cached conversation misses,
  so an edit that far back reads the prompt again from the start.
- A follow-up stores a new cache entry beside the one it extends, and the
  cache evicts the oldest entry first.
- On M1 and M2, two of its kernels compile for 384 to 576 threads a group,
  where an M3 or later runs 768. mlx logs this at every start; no output here
  was wrong.

## Not measured

- Any Mac other than this one: an M2, an M3 or later, or less than 64 GB.
  The patch's M1/M2 paths apply to M1 and M2 only; on M3 and later upstream's
  own paths run, and mlx-serve loads the pack's draft head by itself.
- Coding quality, and what the ablation changes beyond refusals. The guide
  defers to published results.

## References

- mlx-serve: https://github.com/ddalcu/mlx-serve, 26.11.4:
  https://github.com/ddalcu/mlx-serve/releases/tag/v26.11.4,
  its docs and code at the tag: https://github.com/ddalcu/mlx-serve/tree/v26.11.4
- The patch's source: https://github.com/namp/mlx-serve-inkling2-m1
- The model: https://huggingface.co/thinkingmachines/Inkling-2-Mini
- The uncensoring adapter: https://huggingface.co/AtomicChat/Inkling-2-Mini-Uncensored-GGUF
- The previous pack's source: https://huggingface.co/OpenUncensored/Inkling-2-Mini-Uncensored
- mlx-lm's draft support for Inkling 2: https://github.com/ml-explore/mlx-lm/pull/2086
- Upstream issue #1292 (reasoning in `content` when streaming without tools)
  and #1308 (decode collapse on long generations on an M1 Max):
  https://github.com/ddalcu/mlx-serve/issues
