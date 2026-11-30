# The measuring harness

The harness behind every number in [findings](../docs/findings.md). It stops
production, runs one GPU job at a time on `127.0.0.1:8001`, and starts it
again ([the candidate loop](../docs/improving.md#the-candidate-loop)). Items
marked *(not yet)* are planned.

## What it measures

`python3 bench/bench.py run CONFIG` runs the speed panel and writes one row
to `bench/out/ledger.jsonl`. The pack's tokenizer counts the tokens, because
mlx-serve's `completion_tokens` varies up to 2x for the same text. Decode is
the tokens after the first over the time after the first.

| Workload | Stands for | Prompts in one run | Score |
|---|---|---|---|
| `greedy` | Decode, thinking off, temperature 0 | 6, 384 tokens | tok/s |
| `t1` | Decode at the pack's own sampling, thinking off | 6, 384 tokens | tok/s |
| `edit` | Whole-file edits of this repo's scripts, greedy | 3, up to 12,288 tokens | chars/s |
| `think` | Coding asks at effort `medium` | 3, 1,024 tokens | tok/s |
| `thinkdef` | Coding asks at the server's default effort, as an agent client sends a turn | 6, 2,048 tokens | tok/s |
| `conc` | 2 and 4 requests at once, greedy | 1 batch each | total tok/s |
| `prefill` | Prompt reading at 3.1K, 11.8K and 38.5K tokens, written 3K, 12K and 38K elsewhere, cold and unique | 2 each | tok/s |
| `follow` | First token of a follow-up at those sizes | 1 each | s |
| `depth` | 300 greedy tokens behind 35.7K and 71.4K tokens, written 36K and 71K | 1 each | tok/s |

Each workload's range and noise are in [Speed](../docs/production.md#speed).
The run also records the start-to-ready time, the wired memory after each
request (not a peak), and flags: `LOOP:`, `EMPTY:` and `BAD:` for a workload's output,
`VIDEO_ENCODING`, `BACKUP_RUNNING` and `ON_BATTERY`. It refuses to start on
battery. `python3 bench/bench.py show` lists the ledger.

The other steps:

| Step | What it measures | Output | Time |
|---|---|---|---|
| `kld:CONFIG` | KLD and top-1 agreement against the release, short and long passes, with upstream's `tests/inkling2_kld.py` unmodified | `out/kld/` | ~15 min |
| `gates:CONFIG` | 16 graded follow-ups, OpenCode-shaped follow-ups, two long cached sessions, needles at 129K and 242K with a follow-up each | `out/gates-NAME.jsonl` | ~60 min |
| `longgates:CONFIG` | Only the long sessions and the needles | `out/gates-NAME.jsonl` | ~50 min |
| `refuse:CONFIG` | How many of 12 borderline requests the pack declines | `out/refuse-NAME.jsonl` | ~5 min |
| `kldref` | The release's reference logprobs, with mlx-lm | `out/kld/release.*.json` | ~10 min |

The `graded` gate prints a total, such as "passed 16 of 16". The other gates
print rows without a verdict *(not yet)*. Read each against its bound: every
needle is found, and each follow-up shows `cached` close to its prompt length.

## The method

**The keep rule.** A gain counts when the candidate's lowest run beats every
control's highest run on that workload, with at least two runs an arm. A
loss counts when it exceeds about 3% or the workload's noise row in
[Speed](../docs/production.md#speed), whichever is larger. A loss over the
bar ships only as an accepted trade written before the PR opens.

**Drafting changes.** Judge a change to drafting or verify on `thinkdef`, at
the default effort with six or more asks and two or more runs an arm.

**A direct check.** Every window includes a check that observes what the
candidate claims to change.

Each rule below is marked **done** (the harness does it), **by hand** (you
do it when you plan the window), or *(not yet)*.

| Rule | State |
|---|---|
| Stop production and run one GPU job at a time. `window.sh` holds `out/window.lock` | done |
| Refuse to run on battery. Flag a run when a video encoder or Time Machine was busy | done |
| Count tokens with the pack's tokenizer, not the server's count | done |
| A unique nonce opens each prefill and follow-up prompt, so no cache hits | done |
| Score each workload as the median of its prompts | done |
| Alternate the current setup and the candidate, at least two runs an arm (A B A B) | by hand |
| Apply the keep rule above | by hand |
| Discard a run flagged `BACKUP_RUNNING` or `VIDEO_ENCODING`, or one that started under high load | by hand |
| Warm up with one unscored full panel. The first scored run reads prompts slower in 9 of 10 windows | by hand: run an extra control first and discard it |
| Confirm that the drafter loaded and its round timing finished before you trust a number | by hand: read the server log |
| Grow long sessions from the pinned corpus in `out/corpus/`, not from a build tree | by hand |
| A nonce opens each depth, long-session and needle prompt. Today a cold long session can restore from a cache seeded by the depth prompt | *(not yet)* |
| A fresh `--prefix-cache-disk` folder for each run, deleted after | *(not yet)* |
| Score sampled workloads as total tokens over total time, with paired prompts and a bootstrap interval. Today `thinkdef` replies stop at 2,048 tokens and ran 505-2,046, so a median mixes finished and cut-off answers | *(not yet)* |
| Sample memory at 1 Hz: wired and compressed, swap, the server's footprint, GPU in-use memory | *(not yet)* |
| Record the server's `[spec-stats]`, the granted cache budget and the load average in each row, and refuse to start over a load bound | *(not yet)* |
| Record provenance in each row: binary SHA-256, pack config hash, harness commit, a dirty-tree flag | *(not yet)* |
| `bench.py compare CTRL... CAND...` prints each metric's ratio to each control and KEEP, REJECT or TRADE | *(not yet)* |
| A failed step stops the window, and `serve()` stops at once on an HTTP 4xx | *(not yet)*. Today a step that fails logs `FAIL` and the window goes on |
| A workload for each client's request profile (OpenCode now, pi when set up), each profile taken from mlx-serve's own request log line during a real session. Today only the `followtools` gate declares a tool, and no workload returns a tool result | *(not yet)* |
| A greedy check with drafting on and off, for a change to drafting or verify | *(not yet)* |
| The edit check takes exactly one code block equal to the expected file. Today a doubled reply passes | *(not yet)* |

Until the client workloads exist, test a change to client behaviour by hand.
Work on a real task in one OpenCode or pi session past 64K tokens of context.
Note anything refused, dropped or sent again, and each turn's time to start.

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
| `env` | Environment variables to add |
| `workloads` | A subset of the speed workloads. All of them by default |

Paths may start with `~`. `bench/configs/` tracks only `control.json` and
`kv4.json`. Put new configs in `bench/out/configs/`. The configs findings
cites are in `bench/out/2026-11-29/configs/`.

## A window

`window.sh` stops production, runs each step in turn, and starts production
again, even when a step fails. Step paths are relative to `bench/`. With
`--detach` the window runs as a launchd job and survives the terminal:

```sh
sh bench/window.sh --detach kv4 configs/control.json configs/kv4.json configs/control.json configs/kv4.json
tail -f bench/out/logs/window-kv4.log
```

A step is a config, `CMD:CONFIG` for the steps above, or `kldref`. If a
window dies with production stopped, run `sh scripts/3-services.sh`.

`sh bench/build.sh NAME [DIFF...]` builds the pinned tag with both patches
and each diff into `~/.mlx-serve/builds/dev-NAME/mlx-serve`, with `--mlx` for
a diff to MLX. Never run it during a window.

## Once per machine

```sh
python3 bench/corpus.py
"$(brew --prefix python@3.12)/bin/python3.12" -m venv ~/.mlx-serve/builds/venv-mlxlm
~/.mlx-serve/builds/venv-mlxlm/bin/pip install -r bench/requirements-mlxlm.txt
```

`corpus.py` rebuilds the frozen texts in `bench/out/corpus/` from pinned git
revisions. The mlx-lm environment runs the release in its own weights for
`kldref`, which you run once in a window.

Results, logs, outputs and the corpus stay in untracked `bench/out/`. Never
commit them ([where a result goes](../docs/improving.md#where-a-result-goes)).
