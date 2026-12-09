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
reads each metric's noise from `noise.json`. When `bench.py noise` prints a
new series for `noise.json`, update the table here too.

The noise, and the runs an arm that resolve 3% (`bench.py plan 3%`), come
from six control panels of r6 (build `26.12.2-inkling2-m1-f41f9a73`) on
deep-mountain's harness 0015267: ledger rows 220-222 in window base6a and
223-225 in base6b, 2026-12-08. The series holds for release 26.12.2 at the
panel's efforts, so a candidate build of that release reads it too.

| Metric | Noise | Runs an arm for 3% |
|---|---|---|
| `greedy_med`, `t1_med` | 1.3%, 0.9% | 2, 2 |
| `t1_tot` | 2.2% | 5 |
| `edit_chars_med` | 0.5% | 2 |
| `thinkdef_med`, `thinkdef_tot` | 2.6%, 1.6% | 7, 3 |
| `think_med`, `think_tot` | 3.6%, 1.8% | 12, 3 |
| `c2_aggregate`, `c4_aggregate` | 2.1%, 1.6% | 4, 3 |
| `p3k_med`, `p10k_med`, `p30k_med` | 0.3%, 0.1%, 0.1% | 2, 2, 2 |
| `follow_p3k_s`, `follow_p30k_s` | 1.9%, 4.9% | 4, 22 |
| `depth_0`, `depth_1` | 0.9%, 1.6% | 2, 3 |
| `plain_step_ms` | 0.9% | 2 |
| `copy_per_round` | 0.7% | 2 |
| `drafted_per_round` | 2.6% | 7 |
| `plain_share` | 4.5% | 18 |
| `startup_s` | 5.6% | not a keep metric |

Six panels give each figure about ±30%. `follow_p10k_s` has no figure: all
six runs recorded 0.32 s at two decimals, so its noise reads 0, which the
harness refuses, and `compare` leaves it out. The prefill figures are
small, so for prefill the loss bar is its 3% floor, while a gain needs an
interval above 1 that is only about 0.6% wide at 2 v 2.

This series replaced the two before it, since a metric belongs to one
series: the larger of r5's and v26122i's noise at `minimal` (ledger A rows
202-218), and the r1 panels on 26.11.4 for `think`, `thinkdef`, prefill and
the start. Rows on 26.11.4 (r5 and before), and rows from a harness older
than deep-mountain's 0015267, fall in no series now, so `compare` gives
them no verdict.
The error rates below were measured on those older series.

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
