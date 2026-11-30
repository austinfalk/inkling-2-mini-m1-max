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
The run also records:

- the start-to-ready time;
- `mem_peak`: the peaks of a 1 Hz sampler over the whole run, wired plus
  compressed memory, swap, the GPU's in-use memory, and the server's
  footprint every tenth second. `wired_after_gib` is wired memory after the
  last request. Older rows' `wired_peak_gib` is wired memory after requests,
  not a peak;
- `server`: from the server's log, the plain step from `[rounds]`, the
  granted hot-cache budget, and the `[spec-stats]` lines summed;
- `prov`: the SHA-256 of the binary, of its `lib/` folder and of the pack's
  `config.json`, the harness commit and whether tracked files differ from it;
- `env0` and `env1`: power, the full `pmset -g therm`, the load average, and
  video encoder and Time Machine use;
- flags: `LOOP:`, `EMPTY:`, `BAD:` and `ODD:` (an out-of-script character)
  for a workload's output, `VIDEO_ENCODING`, `BACKUP_RUNNING` and
  `ON_BATTERY`.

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
| `gates:CONFIG` | 16 graded follow-ups, OpenCode-shaped follow-ups, 20 sampled answers read for odd characters, two long cached sessions, needles at 129K and 242K with a follow-up each | `out/gates-NAME.jsonl` | ~75 min |
| `longgates:CONFIG` | Only the long sessions and the needles | `out/gates-NAME.jsonl` | ~50 min |
| `odd:CONFIG[:N]` | Out-of-script characters in N coding answers (40 by default) at the server's default effort and sampling: a direct count of random tokens | `out/odd-NAME.jsonl` | ~40 min |
| `grow:CONFIG:TARGET[:restart]` | One conversation grown by 50K-token turns of `out/corpus/grow.txt` to TARGET tokens (such as `720k`), with a decode probe each ~95K, then the needles planted in its first turn, a server restart and its next follow-up with `restart`, and a turn past `--ctx-size` that must be refused | `out/grow-NAME.jsonl` | hours |
| `refuse:CONFIG` | How many of 12 borderline requests the pack declines | `out/refuse-NAME.jsonl` | ~5 min |
| `kldref` | The release's reference logprobs, with mlx-lm | `out/kld/release.*.json` | ~10 min |

Every gate row carries `pass` against its bound, and `why` when it fails. A
gate step ends with one `PASS` or `FAIL` line for each gate and exits
non-zero on a `FAIL`, which stops the window. The bounds, in `bench.py`:

| Gate | Passes when |
|---|---|
| `graded` | all 16 cases pass |
| `followtools`, `longctx` and `needle` follow-ups | `cached` is at least the previous turn's prompt less 64 tokens, and the first token comes within 2 s plus 1 s for each 25K tokens of prompt |
| `longctx` cold sessions | `cached` is at most 64: the nonce leaves nothing to restore |
| `needle` | every code is found, and the follow-up names the right one |
| `odd` | at most 1 answer holds an out-of-script character |
| `grow` | the session reaches TARGET, every code is found, the code survives the restart, and the turn past `--ctx-size` is refused within 60 s |

A needle's `ttft_s` and a long session's `cold_s` are times to the first
token. In older rows they are the time to the end of the answer.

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
| Check every step's config, its keys and its paths before production stops | done: `bench.py check` |
| A failed step stops the window, and production comes back | done |
| `serve()` stops at once on an HTTP 4xx, and retries only a refused connection or a 5xx | done |
| A request fails on a stream error event, a missing `finish_reason` or a finish of `error` | done |
| Refuse to run on battery, or over a load average of 4 after 10 minutes' wait. Flag a run when a video encoder or Time Machine was busy | done |
| Fail a step whose server log shows the drafter did not load, or its round timing did not finish | done |
| Count tokens with the pack's tokenizer, not the server's count | done |
| A unique nonce opens each prefill, follow-up, depth, long-session, needle and growth prompt, so no cache hits | done |
| Score each workload as the median of its prompts, and as total tokens over total time | done |
| Warm up with one unscored full panel. The first scored run reads prompts slower in 9 of 10 windows | done: `window.sh` puts `warm:` of the first speed run's config first, unless a step already warms |
| Alternate the current setup and the candidate, at least two runs an arm (A B A B) | by hand |
| Apply the keep rule above, leaving out a run flagged `BACKUP_RUNNING`, `VIDEO_ENCODING` or `ON_BATTERY`, or started over the load bound | done: `bench.py compare` |
| A verdict on every gate row, and a `PASS` or `FAIL` line for each gate | done |
| The edit check takes exactly one code block equal to the expected file | done |
| A direct count of random tokens: `odd:` and the `ODD:` flag | done |
| Grow long sessions from the pinned corpus `out/corpus/grow.txt`, not from a build tree | done: `grow:` |
| Sample memory at 1 Hz: wired and compressed, swap, the server's footprint, GPU in-use memory | done |
| Record the server's `[spec-stats]`, the granted cache budget, provenance (binary, libraries, pack config, harness commit, dirty flag) and the full `pmset -g therm` in each row | done |
| A fresh `--prefix-cache-disk` folder for each run, deleted after | *(not yet)* |
| Pair sampled prompts across runs and give a bootstrap interval. Today `thinkdef` replies stop at 2,048 tokens and ran 505-2,046 | *(not yet)* |
| A workload for each client's request profile (OpenCode now, pi when set up), each profile taken from mlx-serve's own request log line during a real session. Today only the `followtools` gate declares a tool, and no workload returns a tool result | *(not yet)* |
| A greedy check with drafting on and off, for a change to drafting or verify | *(not yet)* |

`bench.py compare CTRL... vs CAND...` takes ledger line numbers (`-1` is
the last row, and `bench.py show` numbers them) or names (every row of that
name, so only in a ledger of one window), and `--ledger FILE` for another
ledger. For each metric it prints both arms' ranges, the candidate's median
over each control, and `KEEP` (a gain counts), `REJECT` (a loss over the bar
counts) or `-`. Start-to-ready shows as `info` and decides nothing, since a
new build compiles its kernels at its first start. The last line is the
verdict: `KEEP`, `TRADE` (a gain and a loss: ships only as an accepted
trade), `REJECT` or `NEUTRAL` (neither, so only a direct check can justify
the change). The noise bars are `NOISE` in `bench.py`, which `test_bench.py`
checks against [Speed](../docs/production.md#speed).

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
| `conc` | The concurrency levels of `conc`, `[2, 4]` by default |
| `depths` | The prompt sizes of `depth` in tokens, `[32000, 64000]` by default |
| `drafting` | `false` to measure without the drafter, which skips the check that it loaded |
| `name` | The name of the row and its files, the file's name by default |

A key outside this table fails the window before production stops, and so
does a `bin` or `model` that does not exist. Paths may start with `~`. `bench/configs/` tracks only `control.json` and
`kv4.json`. Put new configs in `bench/out/configs/`. The configs findings
cites are in `bench/out/2026-11-29/configs/`.

## A window

`window.sh` checks every step, stops production, runs each step in turn, and
starts production again. A step that fails stops the window: it logs
`FAIL`, names the steps it did not run, and production comes back. A step
path resolves against the folder you call from, then `bench/`. With
`--detach` the window runs as a launchd job and survives the terminal:

```sh
sh bench/window.sh --detach kv4 configs/control.json configs/kv4.json configs/control.json configs/kv4.json
tail -f bench/out/logs/window-kv4.log
python3 bench/bench.py compare -4 -2 vs -3 -1
```

A step is a config (a speed run), `CMD:CONFIG` for the steps above, or
`kldref`. When a speed run would be the first scored step, `window.sh` puts
`warm:` of its config first. If a window dies with production stopped, run
`sh scripts/3-services.sh`.

`sh bench/watch.sh` prints each pinned source's newest revision against its
pin, marking a new one `NEW`, then mlx-serve's commits since the pin that
name a fix, Inkling, sampling, M1 or speculative decoding. It reads public
APIs only, so it runs during a window.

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
revisions: `gate.txt` for the prompts, `grow.txt` (mlx-serve's own source)
for `grow:`, and `kld/`. The mlx-lm environment runs the release in its own weights for
`kldref`, which you run once in a window.

`python3 bench/test_bench.py` tests the harness's pure parts without a
server, and CI runs it. Results, logs, outputs and the corpus stay in
untracked `bench/out/`. Never commit them ([where a result goes](../docs/improving.md#where-a-result-goes)).
