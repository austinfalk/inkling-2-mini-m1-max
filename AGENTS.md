# Working in this repo

Scripts and a guide for a private model server on an M1 Max with 64 GB:
[mlx-serve](https://github.com/ddalcu/mlx-serve) with two patches, serving
Inkling 2 Mini Uncensored behind `tailscale serve` to OpenCode and pi.

## The goal

Inkling 2 Mini, in MLX weights, decoding on this M1 Max as fast as its
memory bandwidth and KV cache allow, with speculative decoding on, for agent
clients. The engine (mlx-serve, Splash or our own), the patches (namp's,
ours or none) and the model (stock or uncensored) each change when a
measurement shows the change gets closer. Use anyone's work. Serve MLX
weights only. Convert a model that ships in another format, and never serve
a GGUF.
[The current gap](docs/production.md#distance-to-the-goal) names the next lever.

**On a client machine**, follow [docs/clients.md](docs/clients.md) step by
step. The server's scripts do not run there.

## Read first

1. `NEXT.md`, if it exists. It is untracked and holds this machine's state,
   the baseline panel and the queue.
2. [docs/production.md](docs/production.md): what production runs now.
3. [Tried and rejected](docs/findings.md#tried-and-rejected) in findings.
   Do not repeat an entry unless its "Reopen if" condition holds.
4. [The candidate loop](docs/improving.md#the-candidate-loop) and
   [where a result goes](docs/improving.md#where-a-result-goes). Run the
   loop's source checks (`sh bench/watch.sh`) at the start of each session.

## Rules

- **Never print the API key or put it on a command line.** A session once
  printed it, and the key had to be replaced. Pass it to curl on stdin with
  `curl_hdr` from `lib.sh`. The Hugging Face token in
  `~/.cache/huggingface/token` gets the same care.
- **The repository is public.** Keep usernames, real hostnames, tailnet
  names, IP addresses, home directory paths and email addresses out of every
  file, commit message, PR text and release note. Use
  `<machine>.<tailnet>.ts.net`, `100.64.0.0/10`, `~` paths and `example.com`.
  `check-public.sh` scans tracked files only, so check the rest yourself.
- **You have no sudo** (`sudo -n` fails). Run what you can unprivileged.
  Give the user each root command with its expected output, and say which
  steps you did not run.
- **Commits are unsigned.** GitHub signs each squash merge, so `main` keeps
  a verified history.
- **Branch and open a PR.** Never push to `main`. The user merges on GitHub.
- **Measure before you change a setting.** Use upstream's published numbers
  when they cover this Mac. Otherwise measure with `bench/` and apply
  [the keep rule](bench/README.md#the-method). Stop the server first, and
  run one GPU job at a time. Change the harness only in its own PR.
- **No client workarounds.** When a client fails, check upstream's docs and
  issues. Do not rewrite requests or add a proxy. Wait for a release, or
  carry a fix in the patch.
- **The user decides when to release.** Write the notes and propose the
  release, naming any open PR that belongs in it. Run `gh release create`
  only when the user says to
  ([cutting a release](docs/improving.md#cutting-a-release)). Before an
  install, ask whether to wait for an open PR, so one `verify.sh` covers
  both. The repository's description and topics are the user's.

## Where things are

- `docs/`: `production.md`, `findings.md` (evidence and verdicts),
  `improving.md` (the loop, pin bumps, releases) and `clients.md`.
- `bench/`: the harness. `scripts/`: the setup steps, `verify.sh`,
  `uninstall.sh` and the CI checks, each sourcing `lib.sh` and `pins.sh`.
- `patches/`: namp's patch, then ours. `config/`: the tailnet policy,
  checksum lists and templates. The untracked `config.env` overrides `lib.sh`.

## Mistakes not to repeat

Each names its check. Until a check exists, do it by hand.

- **A missed upstream fix.** Upstream's sampler fix (#1350) merged while
  windows ran on a build without it. Check: `sh bench/watch.sh` at session
  start.
- **An unstated trade.** r1 lost 3.4% of sampled decode while its text said
  "1-3%". Write the trade down before the PR opens.
- **A cold first run.** A window's first scored run reads prompts slower.
  Check: `window.sh` runs an unscored `warm:` step first.
- **A fix with no direct check of its claim.** The sampler fix's window
  checked only speed and greedy output. A count of random tokens, added
  late, showed the bug absent here, so the fix was not carried. Observe what
  the candidate claims to change in every window. For random tokens: the
  `odd` gate and the `ODD:` flag.
- **No drafter.** A window was void because DFlash 2 never loaded. Check:
  `bench.py` fails a step whose server log shows no drafter or no round
  timing.
- **A pin bump rejected for the wrong cause.** 26.11.4 lowered the
  [command-buffer split](docs/findings.md#this-repos-patch). Bisect a
  slowdown before you reject a bump.
- **Noise read as a result.** Reasoning at the default effort varies 2.9% a
  run, so two runs an arm resolve only about 6%, and the old keep rule
  (lowest candidate over highest control) let no real 2-4% gain show.
  Judged on any of 19 metrics, a neutral change also showed a false gain
  or loss on one of them in 13-22% of same-setup splits. Check: a
  candidate config declares its `targets` before the window (`bench.py
  check` warns), only a target's gain counts, a lone weak loss elsewhere
  asks for a rerun (`CONFIRM`), `bench.py plan` sizes the window, and
  `compare` prints each metric's interval and minimum detectable effect
  ([the method](bench/README.md#the-method)).
- **A microbenchmark that measured the GPU's power state.** Thirty kernel
  variants timed in one process spread 12.9% across ten copies of one
  kernel. Check: three to five arms a process, rotated each round, with two
  copies of the production kernel as an A/A pair, as in
  `bench/out/decode/experts/xf.py`. Read a gap only above the A/A spread.
- **A GPU job without the lock.** An agent's test servers ran without
  `~/.mlx-serve/window.lock` and spoiled 322 of 680 rounds of another
  agent's run. Check: every script that boots a server or times the GPU
  takes the lock first, and its log says when.
- **A cache prime that caused swapping.** Reading the whole 38 GB pack
  before a timed run, when it was already cached, evicted everything else.
  The plain step drifted from 18.9 to 24-33 ms, and a block-ordered A/B read
  the drift as an effect. Check: prime only when the base arm reads slow,
  and run boot-level A/Bs in neighbouring pairs, with free memory recorded
  at each boot.
- **A sampled trace split by kernel family.** Encoder-busy time counts the
  gaps between dispatches, so each family's share overstated it by about
  1.4 times, and three kernel studies chased time that was dispatch cost.
  Check: count dispatches and price an empty one before blaming a kernel.
- **A loaded machine.** A run started under high load entered a median.
  Check: a step waits for the load average to fall under 4, and `compare`
  leaves out an older row that started over it.
- **A repetitive corpus.** Long sessions grown from `.zig-cache` overstated
  decode at depth. Check: `grow:` reads only the pinned `grow.txt`.
- **A false peak.** Wired memory was read after the requests, once after an
  out-of-memory error, and swap left from days earlier was read as
  swapping. Check: a 1 Hz sampler records `mem_peak`, with
  `swapped_out_mib` for what the run wrote to swap.
- **An unread gate.** "Smoke OK" was logged while every needle failed.
  Check: each gate row has a verdict, and a failed gate fails its step.
- **Retries on a 4xx.** A 404 at start cost 30 minutes of retries. Check:
  `serve()` stops on an HTTP 4xx.
- **A typo in a step.** A failed step stops the window, so a bad config
  would cost a window. Check: `window.sh` checks every config before
  production stops.

## Scripts

- Write POSIX `sh`. Make each setup script idempotent, and have it check
  its own result before it reports success. A script that stops the
  endpoint says so and prints how to recover.
- Check every download against a pin. Upstream's `fetch-zig.sh` and
  `fetch-llama.sh` check nothing, so `1-install.sh` checks what they stage.
- `1-install.sh` and `3-services.sh` run as the user, because Homebrew
  refuses root and macOS gives mlx-serve the GPU only in the login session.
  The other setup scripts need sudo, and install root-owned files under
  `/usr/local/etc/llm-server`, `/usr/local/sbin` or `/Library`.
- Call mlx-serve by `MLX_SERVE_BIN`, whose folder names the tag and patch
  checksum, so a new build lands beside the running one.
- Restart launchd jobs with `start_job` and `stop_job` from `lib.sh`.
  `launchctl bootout` returns before the job is gone.
- Before you commit, run what CI runs:

  ```sh
  shellcheck -x -s sh scripts/*.sh config/*.sh bench/*.sh
  python3 bench/test_bench.py
  sh scripts/check-patch.sh
  sh scripts/check-public.sh
  ```
