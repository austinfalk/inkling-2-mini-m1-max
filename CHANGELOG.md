# Changelog

One entry for each [release](docs/improving.md#cutting-a-release), newest
first. Each entry is the release's notes on GitHub.

## r2 (draft)

Not yet released: cut after `verify.sh` passes on the merged build.

- **Changes:** the speed patch's sixth part, four output-projection rows a
  SIMD group on M1 and M2, from upstream's open #1363; its seventh, an FP4
  expert decode with one shift a field. Both byte-identical.
- **Patches:** `inkling2-m1.patch` unchanged. `inkling2-m1-speed.patch`,
  SHA-256 `e1b175ea546f0a9cee92ea5605fa095002a83899224296a3912379a7cd6ae44e`.
- **Speed:** sampled decode about 1-2% faster than r1 and a plain step about
  0.4 ms shorter. The pooled paired 95% interval is 1.1-3.6%, and the larger
  of the two windows showed 0.9%. The FP4 decode took about 1.3% more off the
  plain step. Other workloads unchanged within their noise.
- **Quality:** gates passed; KLD 0.0092 short and 0.0109 long, as r1.

## r1, 2026-11-29

Merge commit `013fc0d` (PR #45). mlx-serve 26.11.4 with namp's rebase, the
DFlash 2 drafter inside the pack, and `--warmup-full`.

- **Build:** `26.11.4-inkling2-m1-7c86e03d`, from mlx-serve `v26.11.4`
  (`45df50e9adf7975bf31ee198c7440ec511c6162e`).
- **Patches:** `inkling2-m1.patch`, namp's `git diff 45df50e9 de6fddb2 -- src`,
  SHA-256 `21f06b14df4fa85a276bd4ff7ab7f138f83d6591ffdd80298fb0275371657ee9`.
  `inkling2-m1-speed.patch`, SHA-256
  `dde843c87d25762bb1a37035a823b9c389518f569492b56d886904bdc84d2f34`.
- **Model:** r0's pack, with the drafter linked into it as `drafter/`.
- **Flags:** r0's, plus `--warmup-full`.
- **Speed:** greedy 52.2-54.0 tok/s, sampled 50.5-51.6, default effort
  54.5-59.8 over 13 panels. The A/B against r0 is in
  [findings](docs/findings.md#mlx-serve-26114-with-namps-rebase).
- **Quality:** gates passed, KLD 0.0109 from the release. Refusals not rerun.
- **Accepted trades:** sampled decode 1.0-3.4% slower than r0, a plain step
  about 3% longer, and 12.3-14.3 s to start against 2.2-4.3 s.
- **Known issues:** upstream's sampler bug
  ([#1350](https://github.com/ddalcu/mlx-serve/pull/1350)) was checked on
  2026-11-29 and does not show here: 0 out-of-script tokens in 42,711 sampled
  tokens, where its stated rate gives about 181.

## r0, 2026-11-27

Merge commit `d5b8d03` (PR #40), backfilled as the first release. The release
converted at 8 bits with AtomicChat's uncensoring and 8-bit KV ([the
pack](docs/findings.md#the-pack)).

- **Build:** `26.11.4-pre-release.1-inkling2-m1-94f12cd0`, from mlx-serve
  `v26.11.4-pre-release.1` (`2fe9be834a601c70ef1a597563026340f0e722fe`).
- **Patches:** `inkling2-m1.patch`, namp's `git diff 83865a4a ab16dcb3 -- src`,
  SHA-256 `0f6b8f0d985facacf4b2acdcb147477e0f5dd2d995463be6553944216b144536`.
  `inkling2-m1-speed.patch`, SHA-256
  `581aa7804ccb5880f087765f2973273983d43a5201b5dbe18975b159b69d3bee`.
- **Model:** the release at `c9d02830` at `--bits 8`, AtomicChat's adapter at
  `c311009c` merged, and DFlash 2 at `4f9088ea`.
- **Flags:** `--ctx-size 262144`, `--prefix-cache-mem 16GB`,
  `--prefill-chunk 4096`, `--kv-quant 8`.
- **Speed:** over 16 panels (2026-11-28 to 11-29), greedy 51.5-53.8 tok/s,
  sampled 49.7-52.7, edits 255-291 chars/s.
- **Quality:** gates passed, KLD 0.0110 from the release, none of 12 borderline
  asks declined.
- **Accepted trades:** decode 7-9% slower short and 14-15% slower at 71K than
  the previous pack, for a pack five times closer to the release.
