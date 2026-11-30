# Production

What the server runs now, and how it measures. Each release rewrites this
page. The evidence is in [findings](findings.md).

## Release

r1, tagged on `013fc0d` (PR #45, merged 2026-11-29). The build folder is
`~/.mlx-serve/builds/26.11.4-inkling2-m1-7c86e03d`: the tag, then the first
8 hex digits of the SHA-256 of both patches joined.

## Pins

`scripts/pins.sh` holds every pin. `1-install.sh` checks each download
against it, and [checking the sources](improving.md#checking-the-sources)
compares each source with its pin.

| Part | Pin | Checked by | Watch |
|---|---|---|---|
| mlx-serve | `v26.11.4`, `45df50e9` | the commit, after the fetch | [releases](https://github.com/ddalcu/mlx-serve/releases) and commits to `main` |
| [namp's patch](findings.md#namps-patch) | `de6fddb2`, SHA-256 `21f06b14` | `scripts/check-patch.sh` applies it to `src/` | [namp/mlx-serve-inkling2-m1](https://github.com/namp/mlx-serve-inkling2-m1) |
| [This repo's patch](findings.md#this-repos-patch), seven parts | SHA-256 `e1b175ea` | `scripts/check-patch.sh` applies it on top | upstream fixes it carries |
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
- No generation rules, so a request that names no effort reasons at `high`
  ([Reasoning effort](findings.md#reasoning-effort)).

## Speed

Thirteen full panels of the r1 code, 2026-11-29 (ledger B rows 12, 15, 17,
18, 19, 21, 23, 24, 26, 27 and 29, ledger A rows 74 and 75). The first seven
ran build `dev-final5`, with the committed patch, and the `-df2` pack, with
the same drafter.

| Workload | Range | Median | Spread |
|---|---|---|---|
| Decode, greedy, short | 52.2-54.0 tok/s | 53.1 | 3% |
| Decode, sampled at the pack's defaults, thinking off | 50.5-51.6 tok/s | 51.2 | 2% |
| Reasoning at the default effort, six asks | 54.5-59.8 tok/s | 57.6 | 10% |
| Reasoning at `medium`, three asks | 53.5-60.4 tok/s | 55.2 | 13% |
| Whole-file edits, 1-4K of context | 299-331 chars/s | 323 | 11% |
| Two requests at once | 58.5-68.2 tok/s | 67.8 | 17% |
| Four requests at once | 72.7-83.5 tok/s | 82.4 | 15% |
| Prompt reading at 3K | 473-548 tok/s | 547 | 16% |
| Prompt reading at 12K | 477-535 tok/s | 533 | 12% |
| Prompt reading at 38K | 455-479 tok/s | 478 | 5% |
| First token of a follow-up at 3K | 0.28-0.29 s | 0.29 | 4% |
| First token of a follow-up at 12K | 0.33 s | 0.33 | 0% |
| First token of a follow-up at 38K | 0.47-0.48 s | 0.47 | 2% |
| Decode after a 36K prompt | 40.6-43.1 tok/s | 41.0 | 6% |
| Decode after a 71K prompt | 35.1-37.3 tok/s | 36.0 | 6% |
| Start to ready | 12.3-14.3 s | 12.3 | 16% |
| Wired memory after the panel's requests, not a peak | 37.7-38.2 GiB | 37.8 | 1% |

The spread is the highest run over the lowest, less one. The
[keep rule](../bench/README.md#the-method) uses each metric's run-to-run
noise instead, a standard deviation over 14 of these panels. The trades
r1 accepted against r0 are in [findings](findings.md#accepted-trades).

## Gates and quality

Window final5, 2026-11-29 (`gates-final5.jsonl` and the `kld` step):

- Graded follow-ups 16 of 16. OpenCode-shaped follow-ups at 3K, 12K and 38K
  all cached, first token in 0.40, 0.43-0.44 and 0.55-1.18 s.
- Two long conversations, 128.7K and 111.4K: cached, follow-ups in 1.02 and
  0.87 s.
- Three codes at 10%, 50% and 90% depth of a 128.7K and a 241.7K prompt: 3 of
  3 each, follow-ups cached in 3.39 and 6.52 s. The cold reads took 369.1 s
  and 914.5 s to the answer, about 349 and 264 tok/s.
- Mean KLD from the release, long pass: 0.0109, top-1 94.8%, perplexity 7.263
  against the release's 7.259. Short pass: 0.0092, top-1 96.0%
  ([The pack](findings.md#the-pack)).
- Refusals: not run on r1. On r0's engine the pack declined none of 12.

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
| Plain step on r1 | 19.1-19.4 ms, median 19.3, 51.8 tok/s | measured, the server's `[rounds]` line at each start, ledger B `logs/control.log` and `logs/f5-ctl.log` |
| Plain step on r0 | 18.6-18.8 ms | measured, `[spec-stats]` `plain_ms`, `bench/out/PLAN.md` 2026-11-28 15:09 |
| Experts (`ups`, `downs`) | 8.73 ms for 1.84 GB, about 211 GB/s, against 5.0 ms at full bandwidth | measured, Metal System Trace of r1, 2026-11-29, `bench/out/decode/results/SUMMARY.md` |
| Trunk and head matrix-vector products (`affine_qmv_fast`) | 7.12 ms for about 1.5 GB, about 210 GB/s, against 4.1 ms | measured, the same trace |
| Output projection (`oproj`) | 1.84 ms for about 0.36 GB, against 1.0 ms | measured, the same trace; the patch narrows it |
| Everything else | about 0.65 ms of kernels and 0.54 ms idle | measured, the same trace |

**The current gap.** The plain step runs at 57% of the bandwidth floor, and
greedy decode at 53.1 against 91 tok/s. The step is kernel-bound: the GPU is
busy 96.6% of a served window. The largest terms are the experts, 3.7 ms over
their floor, and the trunk's matrix-vector products, 3.0 ms over theirs in
the trace. In isolation the trunk's 121 launches take 5.0 ms, their bytes at
365 GB/s plus the launch floor, so the rest of the trace's figure is not in
that kernel. A
drafted round yields more than one token, so 91 tok/s is not the limit
([How close to the limit](findings.md#how-close-to-the-limit)).

## Open levers

Fix output defects first. The levers are ranked by the gap each addresses
times the chance it closes. The estimates are guesses until measured.

1. **Find what in 26.11.4 costs about 0.5 ms a plain step** against r0
   ([Accepted trades](findings.md#accepted-trades)).
2. **The gaps between command buffers.** A forward closes 13 command buffers,
   and the gaps between them total 0.55-0.65 ms a step, nearly all of the
   GPU's idle time (measured, Metal System Trace, 2026-11-30). Every launch
   also pays about 9 us of fill and drain when it depends on the one before.
   Estimate: up to 3% of the step. A one-row kernel for the trunk is closed
   ([Tried and rejected](findings.md#tried-and-rejected)).
3. **The experts' memory access.** In isolation the expert kernels are not
   ALU-bound: dropping the decode math saves 3-6%, while cache-resident
   weights save 11-15%, and an empty launch costs about 33 us when it binds the
   573 MB banks against 11 us for small ones (measured, 2026-11-30). The
   patch's bit-identical FP4 decode rewrite took about 1.3% off the plain step.
4. **MLX's `qmv_mma` at 2 rows and at 9-16 rows**, where verified rows cost
   most ([the row costs](findings.md#how-close-to-the-limit)). Estimate:
   8-12% faster edits, 1-2% faster decode, at low cost.
5. **The drafter's round cost.** A pruned-vocabulary head for DFlash 2's
   block rows, and no greedy sync in `adoptDrafted` (`plugin.zig`).
   Estimate: 2-4% faster reasoning.
6. **A confidence cut on sampled blocks.** `draftsToVerify` (`plugin.zig`)
   verifies the full width when no calibration exists. Estimate: 2-4% faster
   sampled decode. It needs a proof that the output distribution stays exact.
7. **Decode at depth.** Precompute per key in the arithmetic-bound KV read,
   and time the round costs at more than one depth. Estimate: 5-12% deep, at
   high cost.
8. **Upstream since the pin.** A rebase onto `47dbf8ca` was neutral on every
   target in window cand1 (2026-11-30), so it waits for a reason.
9. **megakernel-zoo's engine**, ported to groups of at most 512 threads.
10. **A 6-bit head.** It reads 0.13 GB less a step but changes the output.

## Known issues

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
