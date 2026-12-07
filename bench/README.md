# The measuring harness

The harness behind every number in [findings](../docs/findings.md). It stops
production, runs one GPU job at a time on `127.0.0.1:8001`, and starts it
again ([the candidate loop](../docs/improving.md#the-candidate-loop)). Items
marked *(not yet)* are planned.

## What it measures

`python3 bench/bench.py run CONFIG` runs the speed panel and writes one row
to `bench/out/ledger.jsonl`. The pack's tokenizer counts the tokens, because
mlx-serve's `completion_tokens` varies up to 2x for the same text. Decode is
the tokens after the first over the time after the first. Each workload's
score is the median of its prompts (`KEY_med`), and also every token over
every second of them (`KEY_tot`), which weighs a cut-off answer by its
length. Older rows have only the median.

| Workload | Stands for | Prompts in one run | Score |
|---|---|---|---|
| `greedy` | Decode at `minimal`, temperature 0 | 6, 384 tokens | tok/s |
| `t1` | Decode at `minimal` and the pack's own sampling | 6, 384 tokens | tok/s |
| `edit` | Whole-file edits of this repo's scripts, greedy | 3, up to 12,288 tokens | chars/s |
| `think` | Coding asks at effort `medium` | 3, 1,024 tokens | tok/s |
| `thinkdef` | Coding asks at the server's default effort, as an agent client sends a turn | 6, 2,048 tokens | tok/s |
| `conc` | 2 and 4 requests at once, greedy | 1 batch each | total tok/s |
| `prefill` | Prompt reading at 3.1K, 11.8K and 38.5K tokens, written 3K, 12K and 38K elsewhere, cold and unique | 2 each | tok/s |
| `follow` | First token of a follow-up at those sizes | 1 each | s |
| `depth` | 300 greedy tokens behind 35.7K and 71.4K tokens, written 36K and 71K | 1 each | tok/s |

Each workload's range is in [Speed](../docs/production.md#speed), and its
noise in [the method](#the-method).

**The low-effort workloads ask at `minimal`.** `greedy`, `t1`, `edit`,
`conc`, `follow` and `depth` ask at `PANEL_EFFORT` in `bench.py`, `minimal`
(0.1), the lowest effort that reasons on both sides. They asked at `none`
(0.0) before. mlx-serve 26.11.4 renders `none` as level 0 and the model
still reasons; from 26.12.1, upstream's
[#1400](https://github.com/ddalcu/mlx-serve/pull/1400) starts the answer with
no reasoning when the request declares no tools. So `none` timed reasoning
on 26.11.4 and answers on 26.12.x. In window w26122a (ledger A rows 195-200)
r5's greedy answers held 643-1,309 characters of reasoning and a 26.12.2
build's none.

The series breaks there. Each new row records `panel_effort`. When the arms
mix efforts (rows before the change carry no `panel_effort` and count as
`none`), `compare` lists the rows at each effort and leaves out the metrics
those workloads set: their scores, and the tokens a drafted and a copied
round accept and the plain share, which the server log sums over the whole
run. A target left out is named above the verdict. Prompt reading, `think`,
`thinkdef` and the plain step still compare. `noise` refuses rows of mixed
efforts. A name selects every row of that name, so pick rows by number to
keep one effort. `NOISE`'s rows for those metrics are measured at
`minimal` (below).

Arms at one effort can still time different text. For each workload with
per-request records (greedy, t1, edit, think, thinkdef), `compare` takes
each arm's median reasoning characters and generated tokens over every
request. When the two medians differ by more than `TEXT_BAR`, it prints
`DIFFERENT TEXT` for that workload's metrics in place of a verdict. c2 and
c4 send greedy's prompts, so they follow greedy. When greedy, t1 or edit
differs, the panel effort reads differently, so every metric it moves
(`AT_PANEL_EFFORT`: the follow-ups, depth and the drafted, copied and plain
shares too) gets `DIFFERENT TEXT`. The verdict line then says how many
metrics it left out. `TEXT_BAR` is the largest
gap between two 2-run arms of one setup in ledger A's first 219 rows,
rounded up. One arm reasoning and the other not always passes it. Within
one setup, reasoning length varies a lot on sampled workloads (edit 2.19,
thinkdef 1.07, as a ratio less 1), so the bar catches reasoning switched on
or off, not a modest change in length.

The readiness check, the warm-up and the gates keep their own efforts
(`none` for the warm-up and the long-context gates): they check that the
server answers, caches and finds codes, and time no decode the keep rule
judges.

The run also records:

- the start-to-ready time;
- `mem_peak`: the peaks of a 1 Hz sampler over the whole run (wired plus
  compressed memory, swap in use, the GPU's in-use memory), then
  `swapped_out_mib`, what the run wrote to swap, and `footprint_end_gib`,
  the server's footprint when the run ends. Swap in use is a level that can
  predate the run; `swapped_out_mib` is what the run caused. The footprint
  is read once because sampling it each second slowed prompt reading, and it
  is not a peak. `wired_after_gib` is wired memory after the last request.
  Older rows' `wired_peak_gib` is wired memory after requests, not a peak;
- `server`: from the server's log, the plain step from `[rounds]`, the
  granted hot-cache budget, and the `[spec-stats]` lines summed over the
  run. From them come the mechanism metrics: `plain_step_ms` (the
  `[rounds]` plain step, or the median `plain_ms`), `drafted_per_round` and
  `copy_per_round` (tokens accepted per drafted round and per round copied
  from the prompt), and `plain_share` (the share of decode ticks that
  drafted nothing);
- `prov`: the SHA-256 of the binary, of its `lib/` folder and of the pack's
  `config.json`, the harness commit and whether tracked files differ from it;
- `env0` and `env1`: power, the full `pmset -g therm`, the load average, and
  video encoder and Time Machine use;
- `io_mb_s`: what the disks read and wrote, in MB/s, from the warm-up's
  answer to the last request, less what macOS wrote to swap (swap the server
  causes is its own cost, for `compare` to see). That leaves out another
  process's swap-outs too, and still counts swap-ins. It is a mean over the panel:
  a 20 GB model load in another process, spread over a ~20 min panel, stays
  under the bar. `gpu_events`: the `gpuEvent-*.ips`
  reports macOS wrote to `/Library/Logs/DiagnosticReports` during the run;
- flags: `LOOP:`, `EMPTY:`, `BAD:` and `ODD:` (an out-of-script character)
  for a workload's output, `VIDEO_ENCODING`, `BACKUP_RUNNING`,
  `ON_BATTERY`, `IO_BUSY` (`io_mb_s` over 50) and `GPU_FAULT` (a GPU event
  report). The last five void the row: `compare` and `noise` leave it out.

A step refuses to start on battery, or while the load average stays over 4
for 10 minutes. A server whose log shows no `[inkling2-dflash2] loaded` line,
or no `[rounds]` line under `--warmup-full`, fails the step: drafting is off,
so its numbers do not count. A config with `"drafting": false` measures
without the drafter on purpose. `python3 bench/bench.py show` lists the
ledger.

The other steps:

| Step | What it measures | Output | Time |
|---|---|---|---|
| `warm:CONFIG` | The speed panel, unscored: no ledger row. Run it first in a window | the log | ~17 min |
| `kld:CONFIG` | KLD and top-1 agreement against the release, short and long passes, with upstream's `tests/inkling2_kld.py` unmodified | `out/kld/` | ~15 min |
| `gates:CONFIG` | 16 graded follow-ups, OpenCode-shaped follow-ups, 20 sampled answers read for odd characters, two long cached sessions, needles at 129K, 242K and, with `--ctx-size` over 250K, about 7K under the window, with a follow-up each; a `mem` row after each gate | `out/gates-NAME.jsonl` | ~95 min |
| `longgates:CONFIG` | Only the long sessions and the needles | `out/gates-NAME.jsonl` | ~70 min |
| `odd:CONFIG[:N]` | Out-of-script characters in N coding answers (40 by default) at the server's default effort and sampling: a direct count of random tokens | `out/odd-NAME.jsonl` | ~40 min |
| `grow:CONFIG:TARGET[:restart]` | One conversation grown by 50K-token turns of `out/corpus/grow.txt` to TARGET tokens (such as `720k`), with a decode probe each ~95K, then the needles planted in its first turn, a server restart and its next follow-up with `restart`, and a turn past `--ctx-size` that must be refused | `out/grow-NAME.jsonl` | hours |
| `refuse:CONFIG` | How many of 12 borderline requests the pack declines | `out/refuse-NAME.jsonl` | ~5 min |
| `seedcheck:CONFIG` | One `thinkdef` ask at the default effort and sampling, twice with a fixed `seed` and twice without. `honoured` when the seeded answers match and the others differ, `ignored`, `inconclusive` (all four match) or `rejected` (HTTP 4xx) | `out/seedcheck-NAME.jsonl` | ~2 min |
| `kldref` | The release's reference logprobs, with mlx-lm | `out/kld/release.*.json` | ~10 min |
| `instrument:CONFIG[:CHUNK]` | One build's instrument file (below): KLD captures from two boots and one at `--prefill-chunk` CHUNK, giving the repeatability and the band; the six greedy prompts in the first two | `out/instrument/ENGINE.json` | ~50 min |

Every gate row carries `pass` against its bound, and `why` when it fails. A
gate step ends with one `PASS` or `FAIL` line for each gate and exits
non-zero on a `FAIL`, which stops the window. The bounds, in `bench.py`:

| Gate | Passes when |
|---|---|
| `graded` | all 16 cases pass |
| `followtools`, `longctx` and `needle` follow-ups | `cached` is at least the previous turn's prompt less 64 tokens, and the first token comes within 2 s plus 1 s for each 25K tokens of prompt |
| `longctx` cold sessions | `cached` is at most 64: the nonce leaves nothing to restore |
| `needle` | every code is found, and the follow-up names the right one. Both turns go at the default effort: comparing the codes needs reasoning, and a follow-up at another effort would miss the cache |
| `odd` | at most 1 answer holds an out-of-script character |
| `mem` | the gate before it wrote at most 256 MiB to swap |
| `grow` | the session reaches TARGET, every code is found, the code survives the restart, and the turn past `--ctx-size` is refused within 60 s |

A needle's `ttft_s` and a long session's `cold_s` are times to the first
token. In older rows they are the time to the end of the answer.

## The method

### The instrument check

Before a number on an engine (an mlx-serve release, such as 26.12.2) can
decide anything, its build needs an instrument file. `instrument:CONFIG[:CHUNK]`
boots the build three times, and takes a KLD capture (short and long) in each:

- a and b, the config as given. The KLD of a against b (`aa`) is the
  repeatability. It is 0 when the build is deterministic.
- the config with only `--prefill-chunk` changed, to CHUNK (default 128).
  Its KLD and perplexity against a are the band: what a change of the order
  of the prefill math alone moves. The rule calls such a change
  numerics-only. A KLD capture is an echo request, whose prefill mlx-serve
  caps at 256 tokens whatever `--prefill-chunk` says, so CHUNK must be under
  256 (and under the config's own width). The step refuses otherwise, and
  writes no file when the chunk capture reads the same as a.
- the six greedy prompts, asked in a and b. Which answers differ is
  reported and gates nothing.

It writes `instrument/ENGINE.json` in the results folder, and `ENGINE`
comes from the binary's version string. Without a complete file for each
arm's engine, `compare` prints its lines for reading and ends `VERDICT
NONE`. `kldcompare NAME [ENGINE]` prints upstream's comparison against the
release, for reading. Then, against ENGINE's file (by default NAME's own
engine), it prints each part's movement from that build's capture a, in
KLD and perplexity, beside the band. It ends `PASS-band` when every
movement is within the band, and otherwise with `TRADE: ...; the user
decides`. A better perplexity always passes its half. For an engine upgrade,
name the old engine. The gates are separate. Without the file it gives `NO
VERDICT`. Run `instrument:` once for each engine, in a window, on the
control config; a later run replaces the file. `kld:` records each capture's
engine beside it (`kld/NAME.engine`) after the capture succeeds. A capture
from before this has none, so collect it again.

**The keep rule.** A metric's noise is its standard deviation over its
mean across runs of one setup. With n1 and n2 runs an arm, the smallest
change the runs resolve (MDE) is 2 × noise × √(1/n1 + 1/n2). A metric
needs two runs an arm for a verdict. The candidate's config declares its
`targets` before the window (`bench.py check` warns when a candidate has
none): the tok/s or mechanism metrics the change is for.

- The **interval** is a bootstrap of the candidate/control ratio over each
  arm's runs, widened to at least the ratio ± MDE, since a bootstrap of a
  few runs is too narrow. Where both arms ran the same prompts it pairs
  them: the median over prompts of the candidate's mean rate over the
  control's (`_med`), or total tokens over total time (`_tot`).
- A **gain** counts only on a target: a tok/s target whose interval lies
  above 1, or a mechanism target that improves by more than its MDE.
- A tok/s metric **shows a loss** when its median loss exceeds its bar,
  max(3%, its MDE, 1.5 recorded steps), or its interval lies wholly below
  0.97. The loss counts on a target, when both hold, beyond 1.5 bars, or
  when two or more other metrics show one.
- The verdict is `KEEP` (a gain, no loss), `TRADE` (both: ships only as an
  accepted trade written before the PR opens), `REJECT` (a loss, no gain),
  `CONFIRM` (the one loss is weak and off target: rerun that workload with
  the runs an arm it names, sized to resolve the loss's excess over 3%) or
  `NEUTRAL` (neither).

The noise, and the runs an arm that resolve 3% (`bench.py plan 3%`). The
metrics `minimal` moves (the low-effort workloads' scores and the drafted,
copied and plain shares) and the plain step take the larger of two
setups' noise at `minimal`, six panels each over two windows: r5 (ledger
A rows 204, 205, 209, 213, 214 and 218) and the 26.12.2 build v26122i
(rows 202, 206, 210, 212, 216 and 217). r5 reads less on greedy (0.4%
against 1.8%), `t1_tot`, c2, c4, the 10K and 30K follow-ups and the plain
step, and more on edits, depth and the three shares. The rest come from
the 14 admitted panels of the r1 code (ledger A rows 74, 75, 77 and 79,
ledger B rows 12, 15, 17, 19, 21, 23, 24, 26, 27 and 29):

| Metric | Noise | Runs an arm for 3% |
|---|---|---|
| `greedy_med`, `t1_med` | 1.8%, 0.9% | 3, 2 |
| `t1_tot` | 2.6% | 7 |
| `edit_chars_med` | 0.9% | 2 |
| `thinkdef_med`, `thinkdef_tot` | 2.9%, 2.6% | 8, 7 |
| `think_med`, `think_tot` | 5.0%, 2.6% | 23, 7 |
| `c2_aggregate`, `c4_aggregate` | 2.0%, 0.9% | 4, 2 |
| `p3k_med`, `p10k_med`, `p30k_med` | 4.5%, 3.7%, 2.1% | 18, 13, 4 |
| `follow_p3k_s`, `follow_p10k_s`, `follow_p30k_s` | 1.9%, 1.7%, 1.1% | 4, 3, 2 |
| `depth_0`, `depth_1` | 3.9%, 4.4% | 14, 18 |
| `plain_step_ms` | 0.7% | 2 |
| `copy_per_round` | 1.2% | 2 |
| `drafted_per_round` | 2.5% | 6 |
| `plain_share` | 4.8% | 21 |

Six panels give each figure about ±30%. Three are weaker than that:

- `depth_1`'s 4.4% rests on one r5 panel, row 213 (39.4 tok/s against
  34.9-36.9). Without it, r5 reads 2.2%, and v26122i reads 2.1%.
- `c4_aggregate`'s 0.9% is low for the 26.12.2 builds. g and h, three
  panels each in the same windows, read 2.0% each.
- The prefill rows keep the r1 panels' 2.1-4.5%, where the twelve
  `minimal` panels read 0.0-0.3%.

Each figure is keyed to the series it was measured on (`NOISE_SERIES`):
the pack, the engine's release, the panel effort where it matters, and
the harness. The `minimal` figures hold for the Uncensored 8-bit pack on
26.11.4 and 26.12.2, at `minimal`, from #81's harness on. The r1 figures
hold for that pack on 26.11.4 only. `compare` judges a metric only when
every row lies inside its key, and prints `NOISE OUT OF SERIES` with the
row and the reason otherwise. The verdict then says how many metrics it
left out. A row's release is `prov.engine`, which `run()` reads from the
binary's version string. A row from before that is read the same way from
its binary while the file still matches `prov.bin_sha256`. Rows at `none`
are outside the `minimal` series. So are 26.12.x rows on think, thinkdef
and prefill, until that noise is measured on 26.12.x. A series pools at
least two windows: `test_bench.py` checks it on the ledgers. Rows record
the window they ran in (`window`); for older rows, a gap of over two hours
starts a new window. Measure the noise again when the control setup
changes from r5.

At those runs a real 3% change passes about half the time; twice the
runs make it about 80%. The r1 panels were split at random into two arms
of the same setup, with one declared target, under the r1 noise. They
gave:

- a false `KEEP` in 1% of comparisons at 2 v 2 and 3 v 3;
- a false `REJECT` in 1% at 2 v 2 and 5-12% at 3 v 3;
- `CONFIRM` in 12-15% at 2 v 2 and 18-23% at 3 v 3.

The two `minimal` setups were split every 3 v 3 way, 20 splits a setup,
on the same rows the noise came from. Each showed one false loss in 2 of
20 splits: `depth_0` on r5 and greedy on v26122i. That loss is a
`REJECT` when it falls on the target, `CONFIRM` otherwise.

With each low-effort tok/s metric as the target in turn, a false `KEEP`
came in 1 of 160 split-target pairs on r5 and 3 on v26122i. With the
rows' own targets, v26122i gave 2 false `KEEP`s in 20, both on the plain
step. With r5's noise alone, v26122i's 160 split-target pairs gave:

- a false `REJECT` in 15;
- `CONFIRM` in 64;
- a false `KEEP` in 5;
- `TRADE` in 1.

A mechanism target such as `plain_step_ms` resolves a kernel change at 2
runs an arm where tok/s cannot.

**Drafting changes.** Judge a change to drafting or verify on `thinkdef` at
the default effort, with `drafted_per_round` or `plain_share` as its
target, and size the window with `bench.py plan`.

**A direct check.** Every window includes a check that observes what the
candidate claims to change.

Each rule below is marked **done** (the harness does it), **by hand** (you
do it when you plan the window), or *(not yet)*.

| Rule | State |
|---|---|
| Stop production and run one GPU job at a time. `window.sh` holds `~/.mlx-serve/window.lock`, one lock for every checkout. Outside a window, `bench.py serve` and `kldref` take it themselves, and `bench.py stop` frees a lock `serve` took | done |
| Check every step's config, its keys and its paths before production stops | done: `bench.py check` |
| A failed step stops the window, and production comes back unless `--keep-down` | done |
| `serve()` stops at once on an HTTP 4xx, and retries only a refused connection or a 5xx | done |
| A request fails on a stream error event, a missing `finish_reason` or a finish of `error` | done |
| Refuse to run on battery, or over a load average of 4 after 10 minutes' wait. Flag a run when a video encoder or Time Machine was busy | done |
| Fail a step whose server log shows the drafter did not load, or its round timing did not finish | done |
| Count tokens with the pack's tokenizer, not the server's count | done |
| A unique nonce opens each prefill, follow-up, depth, long-session, needle and growth prompt, so no cache hits | done |
| Score each workload as the median of its prompts, and as total tokens over total time | done |
| Warm up with one unscored full panel. The first scored run reads prompts slower in 9 of 10 windows | done: `window.sh` puts `warm:` of the first speed run's config first, unless a step already warms |
| Alternate the current setup and the candidate (A B A B), with the runs an arm from `bench.py plan EFFECT WORKLOAD...` | by hand |
| Apply the keep rule above, leaving out a run flagged `BACKUP_RUNNING`, `VIDEO_ENCODING`, `ON_BATTERY`, `IO_BUSY` or `GPU_FAULT`, or started over the load bound | done: `bench.py compare` |
| A verdict on every gate row, and a `PASS` or `FAIL` line for each gate | done |
| The edit check takes exactly one code block equal to the expected file | done |
| A direct count of random tokens: `odd:` and the `ODD:` flag | done |
| Grow long sessions from the pinned corpus `out/corpus/grow.txt`, not from a build tree | done: `grow:` |
| Sample memory at 1 Hz: wired and compressed, swap, GPU in-use memory; the server's footprint once at the end | done |
| Record the server's `[spec-stats]`, the granted cache budget, provenance (binary, libraries, pack config, harness commit, dirty flag) and the full `pmset -g therm` in each row | done |
| A fresh `--prefix-cache-disk` folder for each run, deleted after | *(not yet)* |
| Pair sampled prompts across runs and give a bootstrap interval | done: `bench.py compare`. Pairing is by prompt only: the panel sends no `seed`, and `seedcheck:` tells whether mlx-serve would honour one |
| A workload for each client's request profile (OpenCode now, pi when set up), each profile taken from mlx-serve's own request log line during a real session. Today only the `followtools` gate declares a tool, and no workload returns a tool result | *(not yet)* |
| A greedy check with drafting on and off, for a change to drafting or verify | *(not yet)* |

`bench.py compare CTRL... vs CAND...` takes ledger line numbers (`-1` is
the last row, and `bench.py show` numbers them) or names (every row of that
name, so only in a ledger of one window). `--ledger FILE` reads the rows
after it from FILE, and `--effect 2%` sizes the runs for another change. For
each metric it prints both arms' ranges, the median change, the ratio and
its interval, the loss bar, the MDE at the runs given and the runs an arm
that would resolve the effect, then `GAIN`, `LOSS` (shown; whether it
counts is the rule's), `-`, or `info` for start-to-ready (a new build
compiles its kernels at its first start) and for a mechanism metric the
config does not target. A line ends `(target)`, or `(not a target)` when
an untargeted interval lies above 1. A mechanism metric is
compared only when both arms ran the same workloads. When a `seedcheck`
file sits beside the ledger, it prints the newest one's verdict. The last
line is the verdict.

`bench.py plan EFFECT [WORKLOAD...]` prints the runs an arm that resolve
EFFECT for each workload or metric, and the window's length in full panels.
`bench.py noise ROW...` prints each metric's noise across rows of one
setup: the source of `NOISE`'s rows in `bench.py` (the larger of two
setups' for the metrics `minimal` moves and the plain step), which
`test_bench.py` checks against the ledgers when `BENCH_EVIDENCE` is set.

Until the client workloads exist, test a change to client behaviour by hand.
Work on a real task in one OpenCode or pi session past 64K tokens of context.
Note anything refused, dropped or sent again, and each turn's time to start.

### Outside a window

A study outside `window.sh` runs without these checks, but still takes the
lock: any script that times the GPU holds `~/.mlx-serve/window.lock` for its
whole run and refuses if it is held. A shell script calls `gpu_lock` from
`scripts/lib.sh`; a Python study makes the folder and removes it at exit.
A study that holds the lock and then boots through `bench.py` exports
`BENCH_LOCK_HELD=1`, as `window.sh` does, or `bench.py` refuses its own lock.
Three lessons that misled:

- **A microbenchmark measures the GPU's power state too.** Thirty kernel
  variants timed in one process spread 12.9% across ten copies of one
  kernel. Time three to five arms a process, rotated each round, with two
  copies of the production kernel as an A/A pair (as in
  `bench/out/decode/experts/xf.py`), and read a gap only above their spread.
- **A sampled trace counts dispatch gaps as busy.** Split by kernel family,
  each share overstated its kernels by about 1.4 times, and three kernel
  studies chased time that was dispatch cost. Count the dispatches and price
  an empty one before you blame a kernel.
- **A cache prime can cause the swapping it was meant to avoid.** Reading
  the whole 38 GB pack when it was already cached evicted everything else:
  the plain step drifted from 18.9 to 24-33 ms, and a block-ordered A/B read
  the drift as an effect. Prime only when the base arm reads slow, run
  boot-level A/Bs in neighbouring pairs, and record free memory at each boot.

## A config

A JSON file names only what a candidate changes from production. The
harness reads the installed LaunchAgent for the rest, so
`configs/control.json` (`{}`) is the current setup:

```json
{"set": {"--kv-quant": "4"}}
```

| Key | Meaning |
|---|---|
| `bin` | Another mlx-serve binary, such as a build from `bench/build.sh` |
| `model` | Another pack |
| `set` | Flags to add or replace, `{"--flag": "value"}` |
| `drop` | Flags to remove |
| `env` | Environment variables to add; `null` removes one the LaunchAgent sets |
| `workloads` | A subset of the speed workloads. All of them by default |
| `conc` | The concurrency levels of `conc`, `[2, 4]` by default |
| `depths` | The prompt sizes of `depth` in tokens, `[32000, 64000]` by default |
| `drafting` | `false` to measure without the drafter, which skips the check that it loaded |
| `targets` | The metrics the change is for, such as `["thinkdef_med"]` or `["plain_step_ms"]`. Only a target's gain counts. Declare them before the window |
| `name` | The name of the row and its files, the file's name by default |

A key outside this table fails the window before production stops, and so
does a `bin` or `model` that does not exist. Paths may start with `~`. `bench/configs/` tracks only `control.json` and
`kv4.json`. Put new configs in `bench/out/configs/`. The configs findings
cites are in `bench/out/2026-11-29/configs/`.

## A window

`window.sh` refuses to start from a checkout under `/tmp` or `/private/tmp`
(macOS clears them, with any results inside) and from a commit not on
`origin/main` (a row's `prov.harness` must be one anyone can check out).
It checks every step, stops production, runs each step in turn, and
starts production again unless `--keep-down`. A step that fails stops the
window: it logs `FAIL`, names the steps it did not run, and production comes
back the same way. A step path resolves against the folder you call from,
then `bench/`. With `--detach` the window runs as a launchd job and survives
the terminal:

```sh
sh bench/window.sh --detach kv4 configs/control.json configs/kv4.json configs/control.json configs/kv4.json
tail -f "$(python3 bench/bench.py where)/logs/window-kv4.log"
python3 bench/bench.py compare -4 -2 vs -3 -1
```

A step is a config (a speed run), `CMD:CONFIG` for the steps above, or
`kldref`. When a speed run would be the first scored step, `window.sh` puts
`warm:` of its config first. With `--keep-down` the window leaves production
stopped when it ends, for a study that needs its memory. If a window dies
with production stopped, run `sh scripts/3-services.sh`. A window killed hard skips that restore: its step
server keeps running and the lock stays, so first run `python3 bench/bench.py
stop` in its checkout and, when no window runs, `rm -r ~/.mlx-serve/window.lock`.

`sh bench/watch.sh` prints each pinned source's newest revision against its
pin, marking a new one `NEW`, then mlx-serve's commits since the pin that
name a fix, Inkling, sampling, M1 or speculative decoding. It reads public
APIs only, so it runs during a window.

`sh bench/build.sh NAME [DIFF...]` builds the pinned tag with both patches
and each diff into `~/.mlx-serve/builds/dev-NAME/mlx-serve`, with `--mlx` for
a diff to MLX. `--tag TAG COMMIT` builds another upstream tag, in a source
tree of its own with that tag's MLX and libllama, and `--stock` leaves out
both patches. It holds the GPU lock, so it refuses while a window runs.

## Once per machine

```sh
python3 bench/corpus.py
"$(brew --prefix python@3.12)/bin/python3.12" -m venv ~/.mlx-serve/builds/venv-mlxlm
~/.mlx-serve/builds/venv-mlxlm/bin/pip install -r bench/requirements-mlxlm.txt
```

`corpus.py` rebuilds the frozen texts in `corpus/` of the results folder from pinned git
revisions: `gate.txt` for the prompts, `grow.txt` (mlx-serve's own source)
for `grow:`, and `kld/`. The mlx-lm environment runs the release in its own weights for
`kldref`, which you run once in a window.

`python3 bench/test_bench.py` tests the harness's pure parts without a
server, and CI runs it.

## Where results live

Results, logs, outputs and the corpus from every checkout go to one folder
outside the repo: `$BENCH_OUT`, else `~/.mlx-serve/bench/inkling`
(`python3 bench/bench.py where`). A worktree removed takes no ledger with
it, and two checkouts write one ledger. Never commit results ([where a
result goes](../docs/improving.md#where-a-result-goes)).

Checkouts from before this kept results in their own `bench/out/`. While
one does, `bench.py` refuses every command that reads the ledger or writes
a result in the shared folder (a `BENCH_OUT` naming it included), except
`stop`, `plan`, and `compare` and `noise` with `--ledger`. A `BENCH_OUT` of
another folder runs. **Migrate once, when
no window runs:**

1. Wait for every running window to end (`~/.mlx-serve/window.lock` gone).
2. In the main checkout, on a commit with this change:
   `sh bench/migrate-out.sh`. It moves `bench/out` to the results folder
   and leaves a link in its place, so every `bench/out/...` path in the docs
   and ledgers still reads the same files. Run again, it changes nothing.
3. A worktree that wrote results of its own (a window run from `/tmp`):
   append its new ledger rows to the results folder's `ledger.jsonl` by hand,
   copy its other files beside them, then remove the worktree.
4. In any other checkout, `sh bench/migrate-out.sh` links `bench/out` to the
   results folder.
