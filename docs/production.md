# Production

What the server runs now, and how it measures. Each release rewrites this
page. The evidence is in [findings](findings.md).

## Release

r5: the code of PR #70 (`205f8d2`, merged 2026-12-01), with this page
rewritten for it. The build folder is
`~/.mlx-serve/builds/26.11.4-inkling2-m1-0d116a86`: the tag, then the first
8 hex digits of the SHA-256 of both patches joined. r5 is r4 with a ninth
speed-patch part, upstream's `8dfc612`: a request that names no effort, as
OpenCode sends by default, thinks at the template's `high` (0.9) instead of
0, the level of `none`. Decode speed is unchanged. What each release changed
is in [CHANGELOG.md](../CHANGELOG.md).

## Pins

`scripts/pins.sh` holds every pin. `1-install.sh` checks each download
against it, and [checking the sources](improving.md#checking-the-sources)
compares each source with its pin.

| Part | Pin | Checked by | Watch |
|---|---|---|---|
| mlx-serve | `v26.11.4`, `45df50e9` | the commit, after the fetch | [releases](https://github.com/ddalcu/mlx-serve/releases) and commits to `main` |
| [namp's patch](findings.md#namps-patch) | `de6fddb2`, SHA-256 `21f06b14` | `scripts/check-patch.sh` applies it to `src/` | [namp/mlx-serve-inkling2-m1](https://github.com/namp/mlx-serve-inkling2-m1) |
| [This repo's patch](findings.md#this-repos-patch), nine parts | SHA-256 `bff8e7d4` | `scripts/check-patch.sh` applies it on top | upstream fixes it carries |
| Zig | 0.17.0 | `ZIG_SHA256` | the version upstream's `fetch-zig.sh` names |
| libllama | b12110 | `LLAMA_DYLIB_SHA256` | the tag upstream's `fetch-llama.sh` names |
| The release | `thinkingmachines/Inkling-2-Mini` at `c9d02830` | `config/model-source.sha256` | the Hugging Face repo |
| The adapter | `AtomicChat/Inkling-2-Mini-Uncensored-GGUF` at `c311009c` | `config/adapter-source.sha256` | the LoRA file's checksum, since a README edit moves the revision |
| The drafter | `incoai/Inkling-2-Mini-DFlash2` at `4f9088ea` | `config/draft-source.sha256` | the Hugging Face repo, and other Inco drafters for Inkling |
| The converter's packages | `config/convert-requirements.txt` | pip | upstream's converter at the tag |
| The pack | 8-bit, AtomicChat's uncensoring merged | `config/model-pack.sha256` | |

## Flags

`config/com.llmserver.mlx-serve.plist` starts mlx-serve with these
([Settings](findings.md#settings) holds the evidence):

- `--model` the pack, and `--host 127.0.0.1` and `--port` for `tailscale serve`.
- `--api-key-env MLX_SERVE_API_KEY`, so the key stays off the command line.
- `--api-key-strict`, so `tailscale serve`, a loopback client, needs the key.
- `--ctx-size 262144`, a fixed window that clients can configure.
- `--prefix-cache-mem 16GB`, enough for two long conversations and a 242K one.
- `--prefill-chunk 4096`, as fast as 8192 without running out of GPU memory.
- `--kv-quant 8`, 0.001 KLD where 4-bit costs 0.02.
- `--log-file off`, because launchd writes the log.
- `--warmup-full`, which times the drafter's rounds before ready.
- `MLX_MAX_MB_PER_BUFFER=1000000` and `MLX_MAX_OPS_PER_BUFFER=100`, fewer
  Metal command buffers a step ([Command buffers](findings.md#command-buffers)).
- No generation rules, so a request that names no effort reasons at the
  template's default, `high`, with the patch's ninth part
  ([Reasoning effort](findings.md#reasoning-effort)).

## Speed

r5's panel is window effdef1 (2026-12-01, 09:13-12:25): three scored runs
of build `dev-effdef`, r4 plus the ninth part and so r5's sources,
alternating with three of r4, after an unscored warm-up. The r4 baseline is
r4's three production panels (windows vchunk1 and vchunk2, 2026-11-30). The
change is `bench.py compare` against r4's last six runs (windows thinkoff1
and effdef1, 2026-12-01), with `-` inside the metric's noise.

| Workload | r5 range | r5 median | r4 baseline | Change |
|---|---|---|---|---|
| Decode, greedy, short | 53.6-54.9 tok/s | 54.7 | 54.8 | +0.3%, `-` |
| Decode, sampled at the pack's defaults, thinking off | 52.8-53.7 tok/s | 52.8 | 52.2 | +1.1%, `-` |
| Reasoning at the default effort, six asks | 55.5-57.5 tok/s | 57.4 | 58.0 | -1.7%, `-` |
| Reasoning at `medium`, three asks | 56.8-61.6 tok/s | 60.4 | 59.0 | +3.6%, `-` |
| Whole-file edits, 1-4K of context | 362.6-365.7 chars/s | 363.1 | 360 | +1.5%, `-` |
| Two requests at once | 70.2-70.6 tok/s | 70.5 | 70.0 | +0.4%, `-` |
| Four requests at once | 81.3-87.7 tok/s | 85.6 | 85.4 | -2.0%, `-` |
| Prompt reading at 3K | 497-552 tok/s | 524 | 523 | -4.8%, `-` |
| Prompt reading at 12K | 478-537 tok/s | 504 | 504 | -6.1%, drift |
| Prompt reading at 38K | 429-481 tok/s | 449 | 452 | -6.6%, drift |
| First token of a follow-up at 3K | 0.27-0.28 s | 0.28 | 0.28 | `-` |
| First token of a follow-up at 12K | 0.31-0.32 s | 0.32 | 0.32 | `-` |
| First token of a follow-up at 38K | 0.46-0.47 s | 0.46 | 0.46 | `-` |
| Decode after a 36K prompt | 43.0-44.6 tok/s | 43.1 | 44.1 | +1.8%, `-` |
| Decode after a 71K prompt | 36.7-37.2 tok/s | 36.8 | 36.3 | +1.0%, `-` |
| Start to ready | 13.3-31.5 s | 13.3 | 13.3 | the first start of a new build |
| Wired memory after the panel's requests, not a peak | 38.4-38.5 GiB | 38.5 | 38.3 | |

`compare` flagged prompt reading at 12K and 38K as losses. It fell through
the window in both arms: r4 read 537 tok/s at 12K in its first run and 469 in
its last, and r5's last run (504) beat the r4 run before it. At the default
effort r5 reasons at `high` and r4 at 0, so that row times longer answers:
over 18 asks a side the median reasoning was 6,191 characters against 2,967,
and 15 against 8 stopped at the token limit
([This repo's patch](findings.md#this-repos-patch)). The
[keep rule](../bench/README.md#the-method) judges each metric against its
run-to-run noise. The trades r1 accepted against r0 are in
[findings](findings.md#accepted-trades).

From r0 to r5, greedy decode went from 51.5-53.8 tok/s to 53.6-54.9 and
edits from 255-291 chars/s to 363-366 ([CHANGELOG.md](../CHANGELOG.md)).

## Gates and quality

Window effdef1, 2026-12-01, on the r5 code (`gates-effdef.jsonl`), every
gate passed, with 0 MiB written to swap at every check:

- Graded follow-ups 16 of 16. OpenCode-shaped follow-ups with a tool schema
  at 3K, 12K and 38K all cached, first token in 0.36-0.37, 0.41 and 1.20-1.27
  s.
- Two long conversations, 128.7K and 111.4K: cached, follow-ups in 1.01 and
  0.90 s.
- Three codes at 10%, 50% and 90% depth of a 128.8K, a 241.7K and a 253.8K
  prompt: 3 of 3 each, and each follow-up, which asks for the last code
  alphabetically, answered right; r4's were right too (window vchunk1).
  Follow-ups cached in 1.13, 2.42 and 1.90 s; the cold reads
  took 381.2 s, 928.1 s and 1,008.4 s to the first token. Peak wired memory
  55.0 GiB, at the 253.8K needle.
- Out-of-script count: 0 in 30,236 sampled tokens over 20 answers
  ([Known defects](findings.md#known-defects)).
- Mean KLD from the release, not rerun: the ninth part changes only the
  prompt a request with no effort renders. r4's long pass: 0.0109, top-1
  94.8%, perplexity 7.263 against the release's 7.259. Short pass: 0.0092,
  top-1 96.0% ([The pack](findings.md#the-pack)).
- Refusals: not run since r0. On r0's engine the pack declined none of 12.

## Distance to the goal

[The goal](../AGENTS.md#the-goal) is decode as fast as this Mac's memory
bandwidth and KV cache allow. The ceiling below is that limit, and the gap to
it is where the open levers come from.

| Quantity | Value | Label |
|---|---|---|
| Bytes a plain step reads | 4.0 GB: experts 1.84, attention and gates 1.69, head 0.50 | counted from the pack |
| Read bandwidth | about 365 GB/s: MLX's `sum` over 2-4 GB read 357-369 | measured 2026-11-29, `bench/out/decode/results/bw-20261129-2208.json` |
| Floor for a plain step | 11.0 ms | inferred |
| Ceiling at one token a step | 91 tok/s | inferred |
| Plain step on r5 | 18.6-18.8 ms at three starts; a fourth, after a 31.5 s start, read 16.5 | measured, the server's `[rounds]` line, window effdef1's runs and gates |
| Plain step on r4 | 18.8-18.9 ms at three starts | measured, the server's `[rounds]` line, windows vchunk1 and vchunk2 |
| Plain step on r3 | 18.8 ms at each of three starts, 53.2 tok/s | measured, the server's `[rounds]` line, window base-r3 `logs/control.log` |
| Plain step on r0 | 18.6-18.8 ms | measured, `[spec-stats]` `plain_ms`, `bench/out/PLAN.md` 2026-11-28 15:09 |
| GPU busy a forward | 17.54 ms | measured, Metal System Trace of r3 at production's caps, 2026-11-30, `bench/out/decode/budget/` |
| Dispatches a forward | 1,153, of which 699 wait on a barrier for the one before | measured by kernel name, MLX's dispatch log, `bench/out/decode/fuse/results/table-named-dispatches.txt` |
| Cost of one more dependent step in a visit | 3.1-3.3 us | measured: byte-identical dummy steps added 0, 2 and 4 a visit, served plain step, two ladders, `bench/out/decode/fuse/results/probe-*` |
| Idle at the 12 command-buffer boundaries | 0.53 ms | measured, the same trace |
| Idle between steps | 0.6-0.7 ms | measured, r1's served trace: the GPU is busy 96.6% of a served window |

The served step is about 11.0 ms of bytes at the read rate, 2.2 ms for the
699 dependent steps, about 1.2 ms of idle, and about 4 ms of kernel time above
the bytes. Priced one by one, by running each kernel's pass twice a visit,
the eight small inkling2 kernels cost 5.65 ms of the step: the attention read
(`qkv`) 1.60, `oproj` 0.90, `norm` 0.70, `pre` 0.65, `mid` 0.60, `prep` and
`gate` 0.50 each, `qkv_merge` 0.20 (measured, `bench/out/decode/small/results/price-table.txt`).
About 1.3 ms of that is dependent steps and 1.2 ms bytes; `oproj` reads at
its bytes, and `qkv` runs at 5.7 times its. An earlier version of this
table counted 568 dispatches at 9-12 us each. That count was command buffers,
and the price was an empty launch's, so it overstated the dispatch term about
three times. A version before that gave each kernel family a share of sampled
shader time (experts 8.73 ms, trunk 7.12, `oproj` 1.84), which counted the
gaps between dispatches as busy.

**The current gap.** The plain step runs at 59% of the bandwidth floor, and
greedy decode at 54.7 against 91 tok/s. The largest term over the floor is
the small one-row kernels' own time, then the chain of dependent steps. A
drafted round yields more than one
token, so 91 tok/s is not the limit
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
2. **The ninth verified row.** A round's cost jumps about 8.3 ms at 9 rows.
   About 4.9 ms of it is MLX's `affine_qmv_mma` switching to 16 row slots,
   which is arithmetic, and cutting it changes the sums. The other 3.4 ms is
   in mlx-serve's own kernels. The patch's chunked verify took 4.9-11.3 ms off
   rounds of 11-16 rows but only 1.0 ms at 9 and 10. Removing the whole step
   would make copy rounds 7% faster at 0.90 acceptance and 17% at 0.95
   (inferred from `rounds.chooseRows`). Estimate for the mlx-serve part:
   3-6% faster edits.
3. **The drafter's round cost.** A pruned-vocabulary head for DFlash 2's
   block rows, and no greedy sync in `adoptDrafted` (`plugin.zig`).
   Estimate: 2-4% faster reasoning.
4. **A confidence cut on sampled blocks.** `draftsToVerify` (`plugin.zig`)
   verifies the full width when no calibration exists. Estimate: 2-4% faster
   sampled decode. It needs a proof that the output distribution stays exact.
5. **Decode at depth.** Precompute per key in the arithmetic-bound KV read,
   and time the round costs at more than one depth. Estimate: 5-12% deep, at
   high cost.
6. **Upstream since the pin.** A rebase onto `47dbf8ca` was neutral on every
   target in window cand1 (2026-11-30). The next mlx-serve release brings
   [#1400](https://github.com/ddalcu/mlx-serve/pull/1400), which r5 does not
   carry, and is the time to bump.
7. **megakernel-zoo's engine**, ported to groups of at most 512 threads.
8. **A 6-bit head.** It reads 0.13 GB less a step but changes the output.

## Known issues

- Effort `none` still reasons: the level is a hint, and the template's
  minimum does not turn reasoning off. Upstream's #1400 makes `none` skip
  it and comes with the next mlx-serve release
  ([Reasoning effort](findings.md#reasoning-effort)).
- A turn that names no effort reasons about twice as long as on r4, so its
  answer starts later.

- One whole-file edit, a rename in `verify.sh`, is exact on 9 to 13 of 16
  tries at effort `none` ([Known defects](findings.md#known-defects)).
- A prefix-cache match more than 2,048 tokens behind a cached conversation's
  end misses, so an edit that far back reads the prompt again. A follow-up's
  entry sits beside the one it extends, and the oldest is evicted first
  *(source: `src/plugins/inkling2/AGENTS.md`)*.
- MLX logs at each start that 576 and 768 threads a group exceed this GPU's
  512, and the plugin narrows the group *(source: the same file)*.
- Windows above 262,144 tokens are not supported
  ([Long context: not adopted](findings.md#long-context-not-adopted)).
