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
were measured. The key also names 815e8a8 and 98d760b because the pointer
did and does, though `descends()` would admit them in any case. From
98d760b it names the workloads, `all`, so a run of fewer workloads, which
times each one at another point of its run, lies outside it; both series'
rows are full panels, so no row leaves. Its key leaves out the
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
