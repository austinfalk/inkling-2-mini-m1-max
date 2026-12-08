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
| `test_recipe.py` | Checks that `../recipe.json` and these files agree with `scripts/pins.sh`, `scripts/lib.sh` and the LaunchAgent template |

Run the harness from the repository's folder. `check` refuses a config
whose build does not exist, and `control.json` runs production's build,
the folder settings' `bin` names. Build that folder first, with
`sh deep-mountain/bench/build.sh` (no NAME) or `sh scripts/1-install.sh`:

```sh
python3 deep-mountain/bench/bench.py check bench/configs/control.json
python3 deep-mountain/bench/bench.py where
```

Results go to the results home, `~/.deep-mountain/bench/inkling` (`~/.mlx-serve/bench/inkling` links to it once `sh deep-mountain/bench/migrate-home.sh` has run), outside the
repo.

## Inkling's noise and the keep rule's error rates

deep-mountain's [keep rule](../deep-mountain/bench/README.md#the-keep-rule)
reads each metric's noise from `noise.json`. The text below is copied
unchanged from this file as it stood before the harness moved to
deep-mountain: the measurements behind `noise.json` and what the keep rule
got wrong on them. When `bench.py noise` prints a new series for
`noise.json`, update the table here too.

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
