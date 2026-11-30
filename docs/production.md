# Production

What the server runs now, and how it measures. Each release rewrites this
page. The evidence is in [findings](findings.md).

## Release

r3: the code of PR #51 (`abd7420`, merged 2026-11-30), with this page
rewritten for it. The build folder is
`~/.mlx-serve/builds/26.11.4-inkling2-m1-5764fa8a`: the tag, then the first
8 hex digits of the SHA-256 of both patches joined. What each release
changed is in [CHANGELOG.md](../CHANGELOG.md).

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

Five full panels of the r3 code: two on the installed build, window base-r3
(2026-11-30 10:44 and 11:02, after an unscored warm-up), and three on build
`dev-hoist`, window hoist1 (2026-11-30). Hoist1's first run started 33.5 s
cold after a build, and its second ran beside a build, so the start time
leaves out the first and decode after a long prompt leaves out the second.

| Workload | Range | Median | Spread |
|---|---|---|---|
| Decode, greedy, short | 54.3-55.3 tok/s | 54.9 | 2% |
| Decode, sampled at the pack's defaults, thinking off | 52.0-53.4 tok/s | 52.9 | 3% |
| Reasoning at the default effort, six asks | 57.0-59.2 tok/s | 58.5 | 4% |
| Reasoning at `medium`, three asks | 54.6-61.3 tok/s | 59.2 | 12% |
| Whole-file edits, 1-4K of context | 313-337 chars/s | 335 | 8% |
| Two requests at once | 70.0-70.6 tok/s | 70.2 | 1% |
| Four requests at once | 86.7-87.8 tok/s | 86.9 | 1% |
| Prompt reading at 3K | 535-552 tok/s | 538 | 3% |
| Prompt reading at 12K | 510-536 tok/s | 513 | 5% |
| Prompt reading at 38K | 452-470 tok/s | 455 | 4% |
| First token of a follow-up at 3K | 0.27-0.28 s | 0.27 | 4% |
| First token of a follow-up at 12K | 0.32 s | 0.32 | 0% |
| First token of a follow-up at 38K | 0.46-0.48 s | 0.46 | 4% |
| Decode after a 36K prompt | 41.8-46.0 tok/s | 44.0 | 10% |
| Decode after a 71K prompt | 36.4-37.3 tok/s | 37.2 | 2% |
| Start to ready | 13.3 s | 13.3 | 0% |
| Wired memory after the panel's requests, not a peak | 37.8-38.1 GiB | 37.9 | 1% |

The spread is the highest run over the lowest, less one. The
[keep rule](../bench/README.md#the-method) uses each metric's run-to-run
noise instead, a standard deviation over 14 panels of the r1 code. The trades
r1 accepted against r0 are in [findings](findings.md#accepted-trades).

## Gates and quality

Window hoist1, 2026-11-30, on the r3 code (`gates-hoist.jsonl` and the `kld`
step), with 0 MiB written to swap at every check:

- Graded follow-ups 16 of 16. OpenCode-shaped follow-ups with a tool schema
  at 3K, 12K and 38K all cached, first token in 0.37, 0.40-0.41 and
  1.13-1.27 s.
- Two long conversations, 128.7K and 111.4K: cached, follow-ups in 0.96 and
  0.89 s.
- Three codes at 10%, 50% and 90% depth of a 128.8K, a 241.7K and a 253.8K
  prompt: 3 of 3 each, follow-ups cached in 1.16, 2.41 and 1.89 s. The cold
  reads took 377.5 s, 921.2 s and 987.5 s to the first token.
- Out-of-script count: one Cyrillic word in 23,661 sampled tokens over 20
  answers, under the gate's bar. r1's check found 0 in 42,711
  ([Known defects](findings.md#known-defects)).
- Mean KLD from the release, long pass: 0.0109, top-1 94.8%, perplexity 7.263
  against the release's 7.259. Short pass: 0.0092, top-1 96.0%
  ([The pack](findings.md#the-pack)).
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
| Plain step on r3 | 18.8 ms at each of three starts, 53.2 tok/s | measured, the server's `[rounds]` line, window base-r3 `logs/control.log` |
| Plain step on r1 | 19.1-19.4 ms, median 19.3, 51.8 tok/s | measured, the server's `[rounds]` line at each start, ledger B `logs/control.log` and `logs/f5-ctl.log` |
| Plain step on r0 | 18.6-18.8 ms | measured, `[spec-stats]` `plain_ms`, `bench/out/PLAN.md` 2026-11-28 15:09 |
| Experts (`ups`, `downs`) | 8.73 ms for 1.84 GB, about 211 GB/s, against 5.0 ms at full bandwidth | measured, Metal System Trace of r1, 2026-11-29, `bench/out/decode/results/SUMMARY.md` |
| Trunk and head matrix-vector products (`affine_qmv_fast`) | 7.12 ms for about 1.5 GB, about 210 GB/s, against 4.1 ms | measured, the same trace |
| Output projection (`oproj`) | 1.84 ms for about 0.36 GB, against 1.0 ms | measured, the same trace; the patch narrows it |
| Everything else | about 0.65 ms of kernels and 0.54 ms idle | measured, the same trace |

**The current gap.** The plain step runs at 59% of the bandwidth floor, and
greedy decode at 54.9 against 91 tok/s. The step is kernel-bound: the GPU is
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
