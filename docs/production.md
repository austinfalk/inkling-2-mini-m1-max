# Production

What production runs now, and how it measures. This page is rewritten when
production changes. The evidence is in [findings](findings.md).

## What production runs

The server's build, launch and pinned recipes are recorded in
deep-mountain's release for the installed combination
([releases live in deep-mountain](improving.md#releases-live-in-deep-mountain)).
This repo's own releases ended at `r5`.

`recipe.json` serves the plain 8-bit pack and pins upstream `main` at
`b0e52437` under five patches, built as
`~/.mlx-serve/builds/main-b0e52437-r7-pmenvladpin`. No tag names that
commit, so the folder names the branch and the commit instead of a tag and
a patch hash. `build.sh` compiles the folder's name in as the binary's
version (`-Dversion`) and checks `--version` against it, so the name is the
build's identity: renaming the folder changes the binary's bytes.

The pack is the plain 8-bit one, not the uncensored pack `r6` drafted.
`r6` was drafted and never shipped: mlx-serve 26.12.2, with namp's patch
carried onto it by this repo and this repo's patch on top, built as
`~/.mlx-serve/builds/26.12.2-inkling2-m1-f41f9a73` (the tag, then the first
8 hex digits of the SHA-256 of both patches joined). At a matched effort it
showed no change against r5 in decode, edits, reasoning or prompt
reading at three runs a side (pre-fix tools): what it brought is 26.12.2's
upstream fixes, not speed
([mlx-serve 26.12.2](findings.md#mlx-serve-26122-with-namps-patch-carried)).
A request at effort `none` that declares no tools now answers without
reasoning (upstream's #1400), so such turns start sooner and hold less
memory. What each change to production changed is in
[CHANGELOG.md](../CHANGELOG.md).

## Pins

`scripts/pins.sh` holds every pin. `deep-mountain/bench/build.sh` checks
the engine's against `recipe.json`, `1-install.sh` checks each download
against it, and [checking the sources](improving.md#checking-the-sources)
compares each source with its pin.

| Part | Pin | Checked by | Watch |
|---|---|---|---|
| mlx-serve | `main`, `b0e52437`; no tag names it | the commit, after the fetch | [releases](https://github.com/ddalcu/mlx-serve/releases) and commits to `main` |
| [namp's patch](findings.md#namps-patch), carried onto `b0e52437` | `de6fddb2`, SHA-256 `c23f2972` | `scripts/check-patch.sh` applies all five in `recipe.json`'s order | [namp/mlx-serve-inkling2-m1](https://github.com/namp/mlx-serve-inkling2-m1) |
| [This repo's patch](findings.md#this-repos-patch) | SHA-256 `e8aae731` | the same | upstream fixes it carries |
| Per-model buffer limits ([Command buffers](findings.md#command-buffers)) | SHA-256 `cffebc96` | the same | |
| [The prefill-chunk ladder](findings.md#the-prefill-chunk-ladder) | SHA-256 `0ac0a861` | the same | |
| [The hot-cache restore hand-back](findings.md#the-hot-cache-restore-hand-back) | SHA-256 `971cc9d9` | the same | |
| The patch set as a whole | joint SHA-256 `98b110a9` | `MLX_SERVE_PATCHSET`, against `engine.patches` joined in order | |
| Zig | 0.17.1 | `ZIG_SHA256`, against ziglang.org's `index.json` | the version upstream's `fetch-zig.sh` names |
| libllama | b12774 | `LLAMA_DYLIB_SHA256` | the tag upstream's `fetch-llama.sh` names |
| The release | `thinkingmachines/Inkling-2-Mini` at `c9d02830` | `config/model-source.sha256` | the Hugging Face repo |
| The accuracy reference (`bench.py kldref`) | the archived release at `fcd43a42`, settings' `reference`, read-only | its own `SHA256SUMS`. All 10 files `config/model-source.sha256` lists hash the same there as at `c9d02830`, so it is the pinned revision's weights and configs | |
| The drafter | `incoai/Inkling-2-Mini-DFlash2` at `4f9088ea` | `config/draft-source.sha256` | the Hugging Face repo, and other Inco drafters for Inkling |
| The converter's packages | `config/convert-requirements.txt` | pip | upstream's converter at the tag |
| The pack | 8-bit, plain: the converter's output as it is. r6 served it with AtomicChat's uncensoring merged, now dropped; Spellbreaker's pack is the pending alternative | `config/model-pack.sha256` | |

## Flags

`recipe.json`'s `launch` holds Inkling's flags, the ones its release was
measured with ([Settings](findings.md#settings) holds the evidence).
deep-mountain's `serve/` runs them in the shared server, adds the flags it
owns (the model folder, host, port, key and log), and settles in its
`serve.json` the flags the served recipes disagree on
([The server](../deep-mountain/serve/README.md#the-server)).

- `--ctx-size 262144`, a fixed window that clients can configure.
- `--prefix-cache-mem 8GB`, what `serve.json` settles for both served
  recipes and what every window of this engine ran.
- `--prefill-chunk 4096`, as fast as 8192 without running out of GPU memory.
  From this pin it is a ceiling, not a width: a prompt that does not fit at
  4096 is billed narrower rather than refused
  ([the prefill-chunk ladder](findings.md#the-prefill-chunk-ladder)).
- `--kv-quant 8`, 0.001 KLD where 4-bit costs 0.02.
- `--warmup-full`, which times the drafter's rounds before ready.
- `--max-resident-models 3`, mlx-serve's own default, written down so the
  recipe's command line is the one the windows measured and an upstream
  change of that default does not move it.
- `MLX_MAX_MB_PER_BUFFER=1000000` and `MLX_MAX_OPS_PER_BUFFER=100`, fewer
  Metal command buffers a step ([Command buffers](findings.md#command-buffers)).
  Under `serve.json`'s `env` mode `per-model` these do not reach the
  process: each recipe's pair becomes its own model's entry in
  `~/.mlx-serve/model-settings.json`, so Inkling gets them and Qwen4 does
  not.
- No generation rules, so a request that names no effort reasons at the
  template's default, `high`, as mlx-serve renders it from 26.12.1
  ([Reasoning effort](findings.md#reasoning-effort)).

## Speed

**Against stock mlx-serve.** Window stock1 (2026-12-01, 14:47-19:13), same
Mac: stock is upstream mlx-serve `v26.11.4` built from the tag with no
patches, upstream's default flags and MLX's own command-buffer caps, serving
the release as Thinking Machines ships it (`c9d02830`). The r5 arm was
production as installed. This table is r5's; r6's docs PR measures
r6 as installed. Three scored runs of stock alternate with three of r5 after an
unscored warm-up; r5's ranges also hold its three production runs of window
r5base (13:46-14:42). Ranges over each arm's runs; the change is between medians:

| Workload | Stock | r5 | r5 against stock |
|---|---|---|---|
| Decode, greedy, short | 38.1-38.2 tok/s | 54.5-55.3 | +43% |
| Decode, sampled at the pack's defaults | 37.9-38.0 tok/s | 52.0-53.0 | +38% |
| Reasoning with no effort named, six asks | 33.0-34.5 tok/s | 52.8-57.8 | +64% |
| Whole-file edits, 1-4K of context | 82-85 chars/s | 352-364 | 4.4 times |
| Two requests at once | 25.2-25.5 tok/s | 62.4-70.9 | 2.8 times |
| Four requests at once | 42.6-43.4 tok/s | 70.7-87.7 | 1.9 times |
| Prompt reading at 3K | 359-389 tok/s | 440-552 | +28% |
| Prompt reading at 12K | 366-389 tok/s | 427-537 | +22% |
| Prompt reading at 38K | 362-376 tok/s | 403-481 | +14% |
| First token of a follow-up at 3K | 0.38-0.42 s | 0.27-0.28 | 30% sooner |
| First token of a follow-up at 12K | 0.46-0.47 s | 0.31-0.32 | 32% sooner |
| First token of a follow-up at 38K | 0.64-0.66 s | 0.45-0.48 | 28% sooner |
| Decode after a 36K prompt | 30.3-30.7 tok/s | 41.8-43.5 | +38% |
| Decode after a 71K prompt | 25.6-26.0 tok/s | 34.0-37.2 | +39% |
| Switching between two long conversations | 338-412 s to the first token | 0.9-1.0 s | stock re-reads the prompt |
| Start to ready | 3.3-4.4 s | 13.3-14.3 | stock is 9 s quicker |

Every change but start-up is a `GAIN` or outside its noise in `bench.py
compare stock vs r5` (greedy 95% interval +41.7% to +44.8%, edits 4.26 to
4.46 times). Stock serves this model without speculative decoding
(`spec=disabled (inkling2_loop serves serial-only)` in its log): that and
the copied prompt spans account for most of the decode and edit gap. Its
default prefix cache, about 8.8 GB, keeps one long conversation, so a switch
reads the whole prompt again; r5's 16 GB keeps both. Two caveats: the arms
serve different weights (r5's pack is 8-bit with an uncensoring merged, at
0.0109 KLD from the release, see below), and stock renders a request with no
effort at level 0 while r5 renders `high`, so the reasoning row times
different answers at each arm's own default. The rows go stale with each pin
bump.

**Against r5.** Window rg26122 (2026-12-06 13:38-16:36), r6's code,
PR #83's build and r5, three runs each, alternated, the low-effort
workloads at `minimal`
([mlx-serve 26.12.2](findings.md#mlx-serve-26122-with-namps-patch-carried)):
no tok/s metric resolved a change against either (pre-fix tools; three
runs a side resolve 1.8% on greedy decode to 4.7% on reasoning at the
default effort). Greedy decode 54.5-56.4
tok/s against r5's 54.0-54.2 (+3.5% between medians, paired 1.008),
edits 371-374 chars/s against 366-370 (+1.9%, paired 1.017), reasoning at
the default effort 56.9-58.5 against 55.2-57.2 (+0.9%), prompt reading and
the plain step equal, peak memory 46.4-46.7 GiB against 46.2-46.4 (0.37
GiB more between medians; no noise row for memory). #83's
build reads verifies of 6-8 rows with upstream's lanes read, which changes
their bits; it ran as r6 (r6 against it: greedy paired 0.985, edits
1.003, neither resolved). The
first r6 build, merged in PR #82 and never installed, read every verify
with the lanes read: in window ri26122 it decoded 2.6% faster than r5 and
13.1% faster after 36K, but edited about 5.6% slower (paired 0.944). Its
follow-ups 2.1-2.3 times sooner and 1.3 GiB less memory at effort `none`
were upstream's #1400, which answers there without reasoning; neither held
at `minimal`.
From r0 to r5, greedy decode went from 51.5-53.8 tok/s to 54.5-55.3 and
edits from 255-291 chars/s to 352-364 ([CHANGELOG.md](../CHANGELOG.md)).
The [keep rule](../deep-mountain/bench/README.md#the-method) judges each metric against its
run-to-run noise.

## Gates and quality

Window gates26122g, 2026-12-06 19:31-20:33, on r6's build
(`dev-v26122g`, `gates-v26122g.jsonl`), every gate passed, with 0 MiB written
to swap at every check:

- Graded follow-ups 16 of 16. OpenCode-shaped follow-ups with a tool schema
  at 3K, 12K and 38K all cached, first token in 0.36-0.37, 0.39-0.41 and
  1.10-1.26 s (one window; no noise row for these).
- Two long conversations, 128.7K and 111.5K: cached, follow-ups in 0.43 and
  0.39 s. The gate asks at effort `none`, which answers without reasoning
  on 26.12.2, so these do not compare with r5's 1.01 and 0.90 s.
- Three codes at 10%, 50% and 90% depth of a 128.8K, a 241.7K and a 253.8K
  prompt, at the default effort: 3 of 3 each, and each follow-up, which
  asks for the last code alphabetically, answered right. Follow-ups cached
  in 1.18, 2.40 and 1.92 s; the cold reads took 363.5 s, 906.6 s and
  977.2 s to the first token (r5: 381.2, 928.1 and 1,008.4). Peak wired
  memory 53.8 GiB, at the 241.7K needle.
- Out-of-script count: 0 in 30,312 sampled tokens over 20 answers
  ([Known defects](findings.md#known-defects)).
- Mean KLD from the release, measured on the same build on 2026-12-05, not
  in this window: long pass 0.0109, top-1 94.8%, perplexity 7.263 against
  the release's 7.259; short pass 0.0092, top-1 96.0%. Both equal r5's to
  four digits; at full precision r6 is 0.000002 lower on the short pass
  and under 0.000001 lower on the long one, against standard errors of
  0.00023 and 0.00011. Its top-20 logprobs match r5's at 73,422 of 73,722
  positions. Repeats leave nothing to average: r5's files equal those of
  three earlier 26.11.4 builds at every position, so the same-build floor
  on these texts is zero (inferred from that and from the plain path
  repeating exactly across starts). The texts are frozen at
  fixed revisions (`deep-mountain/bench/corpus.py`), not taken from the mlx-serve pin, and
  score the same token ids as the release's reference
  ([The pack](findings.md#the-pack)).
- Soak, 2026-12-06 21:00-22:01 (`~/.deep-mountain/bench/inkling/v26.12.2/soak/`, untracked): one
  hour of two clients at once, shaped as OpenCode 2.4.4 and pi 1.8.0 send a
  turn. Their system prompts, tool schemas, effort and message format were
  captured from one short exchange with each real client. The harness
  answered tool calls read-only, and at least 65% of shell commands came
  back not run, so the model spent turns retrying: the sessions are
  client-shaped, not real use. Each client switched among its open sessions
  and grew one to 120-138K tokens. 239 requests, none failed (no HTTP
  error, stream error or hang; the server log agrees), and the server stayed
  up. No new GPU fault report (`gpuEvent`, checked every 15 s and after)
  appeared. All 213 requests that continued a session reused its prompt from
  the cache. After a switch, pi's 120K follow-ups started in 0.6 s and
  OpenCode's 129K one in 0.8 s, or 21 s while the other client generated.
  234 tool calls, none malformed (known name, valid JSON); 0 out-of-script
  characters in 84,931 generated tokens; peak wired and compressed memory
  49.2 GiB; 0 MiB swapped. The other client's turns waited for their first
  token up to 335 s and 361 s behind the two cold reads (120K and 129K,
  6.2-6.6 minutes each), and 153 s behind a 6,817-token answer.
- Refusals: Inkling uncensored pack: refusal rate not measured (dropped by
  the user, 2026-12-07). On r0's engine the pack declined none of 12
  borderline asks.

#82's build (`dev-v26122h`, window gates26122h, 2026-12-05) and #83's
(`dev-v26122i`, window gates26122i, 2026-12-06) passed the same gates; their
figures are in `gates-v26122h.jsonl` and `gates-v26122i.jsonl`.

## Distance to the goal

The goal is Inkling 2 Mini, in MLX weights, decoding on this M1 Max as fast
as its memory bandwidth and KV cache allow, with speculative decoding on, for
agent clients. The engine, the patches and the model each change only when a
measurement shows the change gets closer. MLX weights only: a model that ships
in another format is converted, and a GGUF is never served. The ceiling below
is that limit, and the gap to it is where the open levers come from.

| Quantity | Value | Label |
|---|---|---|
| Bytes a plain step reads | 4.0 GB: experts 1.84, attention and gates 1.69, head 0.50 | counted from the pack |
| Read bandwidth | about 365 GB/s: MLX's `sum` over 2-4 GB read 357-369 | measured 2026-11-29, `~/.deep-mountain/bench/inkling/decode/results/bw-20261129-2208.json` |
| Floor for a plain step | 11.0 ms | inferred |
| Ceiling at one token a step | 91 tok/s | inferred |
| Plain step on r6 | 18.5-18.8 ms at three starts | measured, the server's `[rounds]` line, window rg26122 |
| Plain step on r5 | 18.6-18.8 ms at three starts; a fourth, after a 31.5 s start, read 16.5 | measured, the server's `[rounds]` line, window effdef1's runs and gates |
| Plain step on r4 | 18.8-18.9 ms at three starts | measured, the server's `[rounds]` line, windows vchunk1 and vchunk2 |
| Plain step on r3 | 18.8 ms at each of three starts, 53.2 tok/s | measured, the server's `[rounds]` line, window base-r3 `logs/control.log` |
| Plain step on r0 | 18.6-18.8 ms | measured, `[spec-stats]` `plain_ms`, `~/.deep-mountain/bench/inkling/PLAN.md` 2026-11-28 15:09 |
| GPU busy a forward | 17.54 ms | measured, Metal System Trace of r3 at production's caps, 2026-11-30, `~/.deep-mountain/bench/inkling/decode/budget/` |
| Dispatches a forward | 1,153, of which 699 wait on a barrier for the one before | measured by kernel name, MLX's dispatch log, `~/.deep-mountain/bench/inkling/decode/fuse/results/table-named-dispatches.txt` |
| Cost of one more dependent step in a visit | 3.1-3.3 us | measured: byte-identical dummy steps added 0, 2 and 4 a visit, served plain step, two ladders, `~/.deep-mountain/bench/inkling/decode/fuse/results/probe-*` |
| Idle at the 12 command-buffer boundaries | 0.53 ms | measured, the same trace |
| Idle between steps | 0.6-0.7 ms | measured, r1's served trace: the GPU is busy 96.6% of a served window |

The served step is about 11.0 ms of bytes at the read rate, 2.2 ms for the
699 dependent steps, about 1.2 ms of idle, and about 4 ms of kernel time above
the bytes. Priced one by one, by running each kernel's pass twice a visit,
the eight small inkling2 kernels cost 5.65 ms of the step: the attention read
(`qkv`) 1.60, `oproj` 0.90, `norm` 0.70, `pre` 0.65, `mid` 0.60, `prep` and
`gate` 0.50 each, `qkv_merge` 0.20 (measured, `~/.deep-mountain/bench/inkling/decode/small/results/price-table.txt`).
About 1.3 ms of that is dependent steps and 1.2 ms bytes; `oproj` reads at
its bytes, and `qkv` runs at 5.7 times its. An earlier version of this
table counted 568 dispatches at 9-12 us each. That count was command buffers,
and the price was an empty launch's, so it overstated the dispatch term about
three times. A version before that gave each kernel family a share of sampled
shader time (experts 8.73 ms, trunk 7.12, `oproj` 1.84), which counted the
gaps between dispatches as busy.

**The current gap.** The plain step runs at 59% of the bandwidth floor, and
r5's greedy decode at 54.7 against 91 tok/s; r6 decodes as r5. The
largest term over the floor is the small one-row kernels' own time, then
the chain of dependent steps. A drafted round yields more than one token,
so 91 tok/s is not the limit
([How close to the limit](findings.md#how-close-to-the-limit)).

## Open levers

Fix output defects first. The levers are ranked by the gap each addresses
times the chance it closes. The estimates are guesses until measured. Closed
since r1: the 0.5 ms a plain step that 26.11.4 cost against r0 (r3's 18.8 ms
matches r0's 18.6-18.8), a one-row trunk kernel and fewer command buffers
([Tried and rejected](findings.md#tried-and-rejected),
[Command buffers](findings.md#command-buffers)).

1. **The attention read's per-key work.** `qkv` costs 1.60 ms a step at 5.7
   times its bytes. Three byte-identical rewrites of it and of `norm` did not
   help ([Tried and rejected](findings.md#tried-and-rejected)): it is bound
   by issuing its per-key dequantize and multiply. What is left changes the
   output: 4-bit KV codes or more keys a split.
2. **Why the lanes read decoded faster.** The first r6 build decoded 2.6%
   faster than r5 at `minimal` and 13.1% faster after 36K (window ri26122).
   r6, with namp's read for every verify, and #83's build, with the lanes
   read at 6-8 rows, both decode as r5 (window rg26122). The first build
   chose 6-row rounds in 13% of its rounds in ri26122 (#83's build 0.9%
   there and 4.0% in rg26122; r6 0.2% and r5 0.1% in rg26122) and 5-row
   rounds in 22% (r6 45%, r5 38%) (`rows_hist` in the server logs, three
   runs an arm, across two windows). The cause is not traced. Estimate: up
   to 2.6% faster decode, without that build's edits loss.
3. **The ninth verified row.** A copy round's cost jumps about 10 ms
   from 8 rows to 9, on r6 (13 starts) and on r5 (29). About 4.9 ms of
   r5's (26.11.4's MLX) is `affine_qmv_mma` switching to 16 row slots,
   which is arithmetic, and cutting it changes the sums. The rest is in
   mlx-serve's own kernels. Removing the whole step would make copy rounds
   7% faster at 0.90 acceptance and 17% at 0.95 (inferred from
   `rounds.chooseRows` on r5's costs). Estimate for the mlx-serve part:
   3-6% faster edits.
4. **The drafter's round cost.** A pruned-vocabulary head for DFlash 2's
   block rows, and no greedy sync in `adoptDrafted` (`plugin.zig`).
   Estimate: 2-4% faster reasoning.
5. **A confidence cut on sampled blocks.** `draftsToVerify` (`plugin.zig`)
   verifies the full width when no calibration exists. Estimate: 2-4% faster
   sampled decode. It needs a proof that the output distribution stays exact.
6. **Decode at depth.** Precompute per key in the arithmetic-bound KV read,
   and time the round costs at more than one depth. Estimate: 5-12% deep, at
   high cost.
7. **Upstream since the pin.** `main` after 26.12.2 fixes the sampled
   DFlash 2 tree kernels (#1503), which an M1 runs when a round batches
   several conversations, and stops a tree walk at an end token (#1500).
   Both change the output, so they come with the next pin bump.
8. **megakernel-zoo's engine**, ported to groups of at most 512 threads.
9. **A 6-bit head.** It reads 0.13 GB less a step but changes the output.

## Known issues

- Effort `none` answers with no reasoning when the request declares no
  tools (upstream's #1400, from 26.12.1), so such an ask that needs
  reasoning, such as comparing codes across a long prompt, should name
  another effort or name no effort
  ([Reasoning effort](findings.md#reasoning-effort)).
- A turn that names no effort reasons about twice as long as on r4, so its
  answer starts later.

- One whole-file edit, a rename in `verify.sh`, was exact on 9 to 13 of 16
  tries at effort `none` on r5, where `none` still reasoned; not measured on
  r6 ([Known defects](findings.md#known-defects)).
- A prefix-cache match more than 2,048 tokens behind a cached conversation's
  end misses, so an edit that far back reads the prompt again. A follow-up's
  entry sits beside the one it extends, and the oldest is evicted first
  *(source: `src/plugins/inkling2/AGENTS.md`)*.
- MLX logs at each start that 576 and 768 threads a group exceed this GPU's
  512, and the plugin narrows the group *(source: the same file)*.
- Windows above 262,144 tokens are not supported
  ([Long context: not adopted](findings.md#long-context-not-adopted)).
