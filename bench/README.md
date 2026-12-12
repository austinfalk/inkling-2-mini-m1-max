# The bench

The harness that qualifies a build is deep-mountain's, held as a git
submodule at `deep-mountain/`. Its guide is
[`deep-mountain/bench/README.md`](../deep-mountain/bench/README.md). If
`deep-mountain/` is empty, run `git submodule update --init`.

This folder holds what the harness needs to know of Inkling 2 Mini:

| File | What it holds |
|---|---|
| `settings.json` | The production binary, pack and source tree, the panel, the gates, and what `watch.sh` checks |
| `noise.json` | Each metric's noise and the rows it holds for |
| `configs/` | Candidate configs. `control.json`, `{}`, is production |
| `test_recipe.py` | Checks that `../recipe.json` and these files agree with `scripts/pins.sh` and `scripts/lib.sh` |

Two of `test_recipe.py`'s checks look at this machine rather than at the
repo, so what they do depends on where you run them:

- `test_paths_agree_with_lib` runs on macOS only, because `lib.sh` reads the
  home folder with `dscl`.
- `test_the_reference_holds_the_pinned_release` runs only where
  `settings.json`'s `pack` is installed. The reference weights are a 20 GB
  download that only the Mac that serves keeps, and nothing here installs
  them, so on a machine doing repo text work the whole check skips and
  `check.sh` passes. Where the pack *is* installed it fails on a `reference`
  that is absent or is not the pinned revision, which is deliberate: that
  machine is the one that runs `bench.py kldref`. Setting `reference` to null
  is the one-line way to say a machine has no reference.

Run the harness from the repository's folder. `check` refuses a config
whose build does not exist, and `control.json` runs production's build,
the folder settings' `bin` names. Build that folder first, with
`sh deep-mountain/bench/build.sh` (no NAME):

```sh
python3 deep-mountain/bench/bench.py check bench/configs/control.json
python3 deep-mountain/bench/bench.py where
```

Results go to the results home, `~/.deep-mountain/bench/inkling`, outside the
repo.

## Inkling's noise and the keep rule's error rates

deep-mountain's [keep rule](../deep-mountain/bench/README.md#the-keep-rule)
reads each metric's noise from `noise.json`. When `bench.py noise` prints a
new series for `noise.json`, update the table here too.

The noise, and the runs an arm that resolve 3% (`bench.py plan 3%`), come
from six control panels of r6 (build `26.12.2-inkling2-m1-f41f9a73`) on
deep-mountain's harness 0015267: ledger rows 220-222 in window base6a and
223-225 in base6b, both on 2026-12-08. The series holds for rows of the
pack `Inkling-2-Mini-Uncensored-8bit`, release 26.12.2, panel `inkling-1`
at its efforts, and a harness that descends from 0015267, where the rows
were measured. The recipe now serves the plain pack `Inkling-2-Mini-8bit`,
which this series does not hold, on a build and launch that no series below
holds either (see "The recipe's build and launch have no series" at the
end). r6's key also names 815e8a8 and 98d760b because the pointer
did and does, though `descends()` would admit them in any case. Its key leaves out the
build, so a candidate build of 26.12.2 reads r6's figures unmeasured. It
also leaves out the launch and the environment, which a key may name from
815e8a8 on. All six rows served one launch and one environment, so naming
them would change no figure. Leaving them out lets a config at other flags
or variables read these figures unmeasured too. `bench.py manifest` prints
the launch and environment each arm would serve, and the rows of another
setup that share its series.

| Metric | Noise | Runs an arm for 3% |
|---|---|---|
| `greedy_med`, `t1_med` | 1.3%, 0.9% | 2, 2 |
| `t1_tot` | 2.2% | 5 |
| `edit_chars_med` | 0.5% | 2 |
| `thinkdef_med`, `thinkdef_tot` | 2.6%, 1.6% | 7, 3 |
| `think_med`, `think_tot` | 3.6%, 1.8% | 12, 3 |
| `c2_aggregate`, `c4_aggregate` | 2.1%, 1.6% | 4, 3 |
| `p3k_med`, `p10k_med`, `p30k_med` | 0.3%, 0.1%, 0.1% | 2, 2, 2 |
| `follow_p3k_s`, `follow_p10k_s`, `follow_p30k_s` | 1.9%, 1.7%, 4.9% | 4, 3, 22 |
| `depth_0`, `depth_1` | 0.9%, 1.6% | 2, 3 |
| `plain_step_ms` | 0.9% | 2 |
| `copy_per_round` | 0.7% | 2 |
| `drafted_per_round` | 2.6% | 7 |
| `plain_share` | 4.5% | 18 |
| `startup_s` | 5.6% | not a keep metric |

Six panels give each figure one standard error of about 32%; its 95% range
is about 0.6 to 2.4 times the figure. These figures need a note:

- `follow_p10k_s` keeps the earlier series' 1.7%, in a series of its own:
  r6's six runs all recorded 0.32 s at two decimals, a noise of 0, which
  the harness refuses.
- `follow_p30k_s`'s 4.9% is mostly the gap between the windows: base6a
  read 0.45-0.46 s, base6b 0.47-0.51 s, and row 223 alone (0.51 s) lifts
  the figure from 2.8%. At 2 v 2 a 30K follow-up loss under about 10%
  passes.
- The prefill figures are 0.1-0.3%, so a prefill gain counts once its
  ratio passes about 1.006 (`p3k_med`) or 1.002 (`p10k_med`,
  `p30k_med`) at 2 v 2. A loss still needs 3%.
- A follow-up gain must also clear 1.5 timer steps (0.01 s each) over the
  control's median, a floor deep-mountain's PR #4 added: 5.6%, 4.7% and
  3.2% on these rows' `follow_p3k_s`, `follow_p10k_s` and
  `follow_p30k_s`. The table's follow-up runs size a loss only, and no
  run count proves a gain under that floor.

Both windows ran on one afternoon, with a Qwen4 window between them. That
window ended at 16:16:54 on a GPU restart (a `gpuEvent` report, progress
timeout), 24 s before base6b's unscored warm-up began; base6b's scored
panels began at 16:34. No row carries a flag.

This series replaced the two before it, since a metric belongs to one
series: the larger of r5's and v26122i's noise at `minimal` (ledger rows
202, 204-206, 209, 210, 212-214 and 216-218), and the r1 panels on
26.11.4 for `think`, `thinkdef`, prefill and the start. Under the older
series, base6a against base6b (rows 220-222 against 223-225) read
`REJECT` on a false `follow_p30k_s` loss, with 8 metrics not judged;
under this one it reads `NEUTRAL`. Over all 20 three-against-three splits
of rows 220-225, judged in-sample with no target, this series gives 16
`NEUTRAL` and 4 `CONFIRM`, and the older one 14 `NEUTRAL`, 4 `CONFIRM`
and 2 `REJECT`, both on `follow_p30k_s`.

The error rates below were measured under the older series. At the runs
an arm the table gives, a real 3% change passes about half the time;
twice the runs make it about 80%.

The r1 panels were split at random into two arms of the same setup, with
one declared target, under the r1 noise. They gave:

- a false `KEEP` in 1% of comparisons at 2 v 2 and 3 v 3;
- a false `REJECT` in 1% at 2 v 2 and 5-12% at 3 v 3;
- `CONFIRM` in 12-15% at 2 v 2 and 18-23% at 3 v 3.

The two `minimal` setups were split every 3 v 3 way, 20 splits a setup,
on the rows the older `minimal` series came from. Each showed one false
loss in 2 of 20 splits: `depth_0` on r5 and greedy on v26122i. That loss is a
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

## Each arm's own series, 2026-12-09 and 2026-12-10

The decisions of 2026-12-09 judge each arm against the noise of its own runs.
Each of the six series below holds one config's rows and nothing else. The key
names the model, the build, the launch, the environment, the workloads and the
pack switched to before the panel. `bench.py noise` printed each entry from
the config's own rows, all from main, with one change noted below. Series 0
and 1 gain `workloads: all`. Their pack already keeps every row below out of
them, so they select the same rows as before; the field keeps a future
prefill-only run of the Uncensored pack out too.

| Config | What it serves |
|---|---|
| `inkpf` | `Inkling-2-Mini-8bit` on r6 at the recipe launch, prefill and follow-ups only |
| `inkdefchunk` | the same without `--prefill-chunk`, which the server sizes down to 1024 |
| `ink8` | `Inkling-2-Mini-8bit` on r6 at the recipe launch, the full panel |
| `inksb` | `Inkling-2-Mini-Spellbreaker-8bit`, otherwise as `ink8` |
| `inkshared` | `ink8` at shared launch S after a switch to Qwen4 and back, with the recipe's `MLX_MAX_*` environment |
| `inksharedne` | `inkshared` without the `MLX_MAX_*` environment |

Each figure is the noise in percent. A `-` marks a metric the arm did not
run, or one that read exactly the same value in all five runs.

| Metric | `inkpf` | `inkdefchunk` | `ink8` | `inksb` | `inkshared` | `inksharedne` |
|---|---|---|---|---|---|---|
| `p3k_med` | 0.1% | 0.1% | 0.2% | 0.1% | 0.3% | 0.2% |
| `p10k_med` | 0.1% | 0.1% | 0.1% | 0.1% | 0.1% | 0.1% |
| `follow_p3k_s` | 2.0% | - | 1.6% | 2.0% | - | 1.7% |
| `plain_step_ms` | 1.5% | 0.2% | 1.4% | 4.9% | 0.3% | 0.2% |
| `drafted_per_round` | 24.3% | 23.2% | 1.6% | 3.9% | 3.1% | 3.2% |
| `plain_share` | 23.7% | 26.8% | 4.5% | 14.8% | 3.4% | 3.5% |
| `p30k_med` | 0.1% | 0.1% | 0.1% | 0.1% | 0.1% | 0.1% |
| `follow_p30k_s` | - | 1.2% | 2.5% | 1.9% | 1.8% | 1.2% |
| `startup_s` | - | 3.6% | 6.4% | 45.4% | 8.4% | 3.4% |
| `greedy_med` | - | - | 1.2% | 1.1% | 1.1% | 0.8% |
| `t1_med` | - | - | 1.7% | 1.9% | 0.6% | 1.5% |
| `t1_tot` | - | - | 2.5% | 2.1% | 0.9% | 1.0% |
| `edit_chars_med` | - | - | 0.6% | 0.6% | 0.7% | 0.3% |
| `think_med` | - | - | 4.8% | 5.4% | 2.5% | 6.0% |
| `think_tot` | - | - | 3.3% | 3.3% | 2.2% | 3.7% |
| `thinkdef_med` | - | - | 3.1% | 4.6% | 2.0% | 3.0% |
| `thinkdef_tot` | - | - | 2.3% | 3.1% | 1.4% | 2.7% |
| `c2_aggregate` | - | - | 1.6% | 2.1% | 2.9% | 1.8% |
| `c4_aggregate` | - | - | 2.9% | 0.9% | 2.4% | 2.9% |
| `follow_p10k_s` | - | - | 1.4% | 25.9% | 1.6% | 10.6% |
| `depth_0` | - | - | 5.9% | 3.2% | 3.3% | 4.6% |
| `depth_1` | - | - | 3.9% | 4.0% | 2.3% | 4.5% |
| `copy_per_round` | - | - | 1.2% | 1.0% | 0.5% | 1.1% |

- `inkpf`: 235, 236, 239 in window e5i-1; 241, 242 in window e5i-2
- `inkdefchunk`: 234, 237, 238 in window e5i-1; 240, 243 in window e5i-2
- `ink8`: 226, 230 in window ink1; 232 in window ink1b; 246 in window si-1; 257 in window si-2
- `inksb`: 227, 231 in window ink1; 233 in window ink1b; 249 in window si-1; 254 in window si-2
- `inkshared`: 244, 248, 250 in window si-1; 253, 255 in window si-2
- `inksharedne`: 245, 247, 251 in window si-1; 252, 256 in window si-2

Five runs give each figure a standard error of about 35%. These figures need
a note:

- Six prefill figures are set by hand to 0.1% (0.001), the floor of the
  harness's three decimals: `inkpf`'s `p30k_med`, `inkdefchunk`'s
  `p10k_med` and `p30k_med`, `inksb`'s `p30k_med`, and `inksharedne`'s
  `p10k_med` and `p30k_med`. Their runs varied by under 0.05% (for example
  `inkdefchunk`'s `p10k_med`: 499.1, 498.8, 499.1, 499.1, 499.0).
  `bench.py noise` rounds such a figure to 0 and leaves the metric out, and
  `compare` then judges nothing on it. The floor is an upper bound on what
  was measured, and the 3% loss bar dominates it.
- Six metrics read exactly the same value in all five runs and stay out of
  their arm's entry, because `check` refuses a noise of 0: `inkpf`'s
  `follow_p10k_s`, `follow_p30k_s` and `startup_s`, `inkdefchunk`'s
  `follow_p3k_s` and `follow_p10k_s`, and `inkshared`'s `follow_p3k_s`.
  Series 0 or 1 holds each of them, so `compare` reads `NOISE OUT OF SERIES`
  for that arm's rows and does not judge the metric. No arm borrows another
  arm's figure.
- One run moves some figures a lot. The largest: row 227, `inksb`'s first
  load of the pack from disk, gives its `startup_s` (45.4%: 32.5 s against
  14.3 s), its `plain_step_ms` (4.9%: 16.8 ms against 18.7-18.9) and most
  of its `plain_share` (14.8%: 0.698 against 0.48-0.55). `inksb`'s
  `follow_p10k_s` (25.9%) is row 254's 0.53 s against 0.32 s, and
  `inksharedne`'s (10.6%) is row 256's 0.40 s. Without row 249 (40.0
  against 36.4-37.0) `inksb`'s `depth_1` would read 0.7%, not 4.0%; without
  row 233, its `thinkdef_med` 1.5%, not 4.6%; without row 256,
  `inksharedne`'s `think_med` 2.7%, not 6.0%. `inkdefchunk`'s and
  `inksharedne`'s `startup_s` (3.6%, 3.4%) are one 13.3 s run each (rows
  243 and 252) against 12.3 s. Each widens its arm's loss bar on that metric.
- `drafted_per_round` and `plain_share` are 23-27% on the prefill-only
  arms, which decode few tokens. No decision reads them there.
- Rows 228 (`ink8`) and 229 (`inksb`) lie inside these keys but stay out of
  the figures: a reviewer's disk reads ran during them. Their arms carry no
  void flag, so `compare` by config name takes them in; compare those arms
  by row number. A by-name compare also takes in rows a later window adds
  inside a key, such as `inkshared`'s runs in window pe-1.
- No row carries a flag that voids it. `ink8`'s rows 232 and 246 carry
  `ODD:thinkdef`, which voids nothing. Row 249 (`inksb`) read 12.5 MB/s of
  disk while its requests ran, against 3.0-7.7 MB/s for the other
  Spellbreaker rows and the harness's 50 MB/s bar.
- `inkpmenv`, the per-model environment check in window pe-1, runs another
  build (`dev-inkling-pmenv`), so its rows fall outside every series here.
  That check reads `inkshared`'s figures by hand. Its own series is below.

## Both packs on the per-model environment build, 2026-12-10 and 2026-12-11

Two more series, one a config, each the entry `bench.py noise` printed over
that config's clean runs, unedited. Both run the build `dev-inkling-pmenv`,
which carries the per-model buffer-limit patch: the server reads each pack's
buffer limits from `~/.mlx-serve/model-settings.json`, and the launch sets no
`MLX_MAX_*` environment. The file gave each Inkling pack 100 operations and
1000000 MB a buffer, and Qwen4 no entry. Both run at shared launch S after a
switch to Qwen4 and back, as `inkshared` does. The key names the build, so
neither series takes in the rows of the series above.

| Config | What it serves |
|---|---|
| `inkpmenv` | `Inkling-2-Mini-8bit` on `dev-inkling-pmenv` at S after a switch to Qwen4 and back, its buffer limits from the settings file |
| `inksbpmenv` | `Inkling-2-Mini-Spellbreaker-8bit`, otherwise as `inkpmenv` |

Each figure is the noise in percent. A `-` marks a metric that read exactly
the same value in all five runs.

| Metric | `inkpmenv` | `inksbpmenv` |
|---|---|---|
| `greedy_med` | 0.9% | 3.4% |
| `t1_med`, `t1_tot` | 1.2%, 1.7% | 0.5%, 0.5% |
| `edit_chars_med` | 0.7% | 0.6% |
| `think_med`, `think_tot` | 3.4%, 3.8% | 4.6%, 3.1% |
| `thinkdef_med`, `thinkdef_tot` | 1.9%, 1.5% | 1.2%, 1.6% |
| `c2_aggregate`, `c4_aggregate` | 1.7%, 2.8% | 2.1%, 1.3% |
| `p3k_med`, `p10k_med`, `p30k_med` | 0.1%, 0.1%, 0.1% | 0.3%, 0.1%, 0.1% |
| `follow_p3k_s` | - | - |
| `follow_p10k_s`, `follow_p30k_s` | 1.3%, 5.0% | 4.0%, 0.9% |
| `startup_s` | 3.9% | 3.9% |
| `depth_0`, `depth_1` | 5.2%, 1.8% | 9.1%, 3.0% |
| `plain_step_ms` | 0.6% | 1.1% |
| `drafted_per_round`, `copy_per_round` | 4.3%, 1.1% | 2.9%, 0.4% |
| `plain_share` | 6.3% | 4.3% |

- `inkpmenv`: 258 in window pe-1; 272, 274 in window qi-1; 276, 279 in window qi-2
- `inksbpmenv`: 271, 273, 275 in window qi-1; 277, 278 in window qi-2

Five runs give each figure a standard error of about 35%. These figures need
a note:

- A row is kept when it has no void flag, no backup during it, and no CPU
  job running while it was timed. Two kept rows bend that rule, as the next
  note says. Rows 260 and 262 (`inkpmenv`, pe-1) lie inside the key but stay
  out of the figures: other agents' CPU jobs ran during both, before the CPU
  slot paused its jobs during scored steps. The same holds for `inkshared`'s
  row 261 in pe-1. All three are recorded as excluded outside the repo. At
  this submodule commit, any selection by config name still takes them in:
  `compare`, and the rows `manifest` counts and pools. So compare these
  arms by row number.
- Two kept rows had something beside them:
  - Row 272 ran beside two Python starts of about 30 ms each.
  - Row 276's run step began 4 s before a CPU build was paused. The harness
    then waited out a load of 4.6 against its 4.0 guard, and the row started
    at a load of 3.87, the highest of the ten. Its `startup_s` read 13.3 s,
    inside the others' 13.3-14.3. The build stayed paused, still resident,
    beside all four of qi-2's runs, and resumed after them.

  Both entries leave `confound` null, as `bench.py noise` printed them. A
  value there would make the harness refuse the series, so these notes stand
  in for it.
- In window pe-1 the settings file named the plain pack alone; in qi-1 and
  qi-2 it named both Inkling packs, at the same values. The harness appends
  each config's server log, so the logs hold every start: 14 of `inkpmenv`
  (pe-1, qi-1, qi-2, and instrument window ins-1 with the same settings file) and 7
  of `inksbpmenv`. Inkling read 100/1000000 from its setting at 28 of 28
  plain loads and 14 of 14 Spellbreaker loads, and Qwen4 read its defaults
  (50/50) at all 21 of its loads. Neither the key nor a row records the
  settings file. A run of these configs without it would serve the defaults
  and still fall inside these keys; only the log's `[buffer-limits]` lines
  would show it.
- `follow_p3k_s` read 0.28 s in all ten runs, so `bench.py noise` leaves it
  out of both entries, since `check` refuses a noise of 0. No series holds it
  for these rows, so `compare` reads `NOISE OUT OF SERIES` for it and does
  not judge it. No arm borrows another arm's figure.
- One run moves some figures a lot:
  - `inksbpmenv`'s `greedy_med` (3.4%) is mostly row 275's 58.5 tok/s against
    54.1-56.7. Without it the figure is 2.2%.
  - Its `think_med` (4.6%) is mostly row 273's 64.1 against 57.4-59.7.
    Without it the figure is 1.8%.
  - Its `c2_aggregate` (2.1%) is mostly row 277's 78.2 against 74.0-76.1.
    Without it the figure is 1.2%.
  - Its `depth_0` (9.1%) spreads over every run, 42.5-52.7 tok/s. Leaving
    out the highest run, row 271, gives 6.3%.
  - Its `follow_p10k_s` (4.0%) is row 273's 0.36 s against 0.33 s.
  - `inkpmenv`'s `follow_p30k_s` (5.0%) is rows 274 and 276 at 0.53 and
    0.52 s against 0.48 s.
  - Its `depth_0` (5.2%) is mostly row 274's 42.0 tok/s against 45.0-48.0.
  - Its `think_med` (3.4%) is mostly row 274's 55.4 against 57.6-60.4.
    Without it the figure is 2.0%.
  - Its `c4_aggregate` (2.8%) is mostly row 276's 94.4 against 88.8-91.8.
    Without it the figure is 1.6%.
- No row carries a flag.

## The recipe's build and launch have no series

`recipe.json` now pins `main` at `b0e52437` and serves launch S
(`--prefix-cache-mem 8GB`, `--max-resident-models 3`), built as
`main-b0e52437-r7-pmenvladpin`. A series key names the build and the
launch, so every series above falls outside a row of that setup, and
`compare` reads `NOISE OUT OF SERIES` for it. This file adds no series for
it, because the ledger holds two rows of that build (281 and 282, config
`inkr7n2`, window r2i-s) and none of a control, and the rule above is five
clean runs over two windows of the arm's own setup. Re-keying a series
above onto this build and launch would hand `compare` a spread it never
measured, which is worse than no verdict. Five control runs over two
windows, then `bench.py noise` over them, in a PR of its own, is what gives
this setup a series.

One thing to expect when those rows arrive: the harness reads a row's
`release` from its binary, and it recognises a release only by a tag, so a
row measured on a `main-...` build records `engine: null`. That is not a
fault in the row. It does mean a series key that names `release` will not
hold such a row, so a key written for this build should leave `release` out.

Two things did **not** change a key:

- **The pack moved** on 2026-12-12, from `~/.mlx-serve/models/local/`
  to `~/.mlx-serve/models/`, flat beside the other served packs. The
  harness keys the pack by its folder's name, not its path
  (`pack_of` in `bench.py`), and only the parent changed, so every series'
  `model` value still selects the same rows.
- **The pack's bytes** are the same across the move. Every entry of
  `config/model-pack.sha256` verifies against the pack at its new path
  (five of five: the four shards and `mtp.safetensors`), and the pack's
  `drafter` link now resolves to `~/.mlx-serve/drafters/Inkling-2-Mini-DFlash2`.
