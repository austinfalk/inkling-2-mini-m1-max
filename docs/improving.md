# Improving the setup

How a candidate goes from an idea to a release: a new mlx-serve tag, a patch
change, a flag, a pack or a draft model. The harness is deep-mountain's,
the submodule at `deep-mountain/`, and its guide is
[deep-mountain/bench/README.md](../deep-mountain/bench/README.md). Run its
commands from the repository's folder. Do a step marked *(not yet)* by hand.

## The candidate loop

Stop at the first step a candidate fails.

1. **Pick a candidate.** Take a new upstream revision from [checking the
   sources](#checking-the-sources) (`sh deep-mountain/bench/watch.sh`), or the top
   item in [open levers](production.md#open-levers). Rerun an entry of [tried
   and rejected](findings.md#tried-and-rejected) only when its "Reopen if"
   condition holds. Evidence: the queue in `NEXT.md`.
2. **Build it beside production.** Build a code change with
   `sh deep-mountain/bench/build.sh NAME change.diff`, and a new tag with
   `sh deep-mountain/bench/build.sh --tag TAG COMMIT NAME [DIFF...]` (`--stock` for
   upstream as released) before [a pin bump](#a-pin-bump). Put a new pack
   in its own folder under `~/.mlx-serve/models/`, beside the served packs;
   downloads that are not packs go under `~/.mlx-serve/sources/` or
   `~/.mlx-serve/drafters/`, because the server lists what it finds in the
   model folder. Write a config that names what
   changes. Never download while a window runs; `build.sh` holds the GPU
   lock and refuses while one runs. Evidence: the config in `configs/` in
   the results home.
3. **Measure it in a window** by [the method](../deep-mountain/bench/README.md#the-method).
   Each build folder, production's and the candidate's, needs its own
   [instrument check](../deep-mountain/bench/README.md#the-instrument-check):
   run `instrument:` on its config once, in a window. Until it has one,
   `compare` ends `VERDICT NONE` and the gates print `NO VERDICT` for that
   build. For a new pack, run `kld:` first. Declare the workload or mechanism
   metric the change is for in the config's `targets`, write down the effect
   you expect, and get the runs an arm from `bench.py plan EFFECT WORKLOAD`:
   8 for 3% on `thinkdef`, 2 for the plain step. Then run the current setup
   and the candidate in turn that many times (`window.sh` adds the unscored
   warm-up), then `gates:` on the candidate, and `refuse:` for a new pack.
   Read the verdict of `bench.py compare` and each gate's `PASS` or `FAIL`
   line. Evidence: rows in `ledger.jsonl` and a line for each window in
   `PLAN.md`, both in the results home, with each gate's result.
4. **Open a PR.** Write or update the decision's section in
   [findings](findings.md), with ranges, the run count and a verdict line
   (Kept, Rejected, Accepted trade or Not adopted). An adoption also updates
   [production.md](production.md) and adds a draft
   [CHANGELOG.md](../CHANGELOG.md) entry. A rejection is a findings-only PR.
   The PR body states the one change, the window and its arms in run order,
   each workload's ranges against the controls', its interval and MDE, the
   gates and KLD, any accepted trade, and the date of the upstream check.
5. **Install it.** The user merges on GitHub. If another PR that changes the
   install is open, ask whether to wait for it, so one `verify.sh` covers both.
   Then run `sh deep-mountain/bench/build.sh`, `sh scripts/1-install.sh` and
   `sh deep-mountain/serve/install.sh`. Give the user
   `sudo sh deep-mountain/serve/verify.sh` and its expected `0 failure(s)`.
   Run a production panel and record it in `NEXT.md` as the new baseline.
6. **Cut the release** by [cutting a release](#cutting-a-release).

A harness change lands in deep-mountain. Moving the `deep-mountain` pointer
here is its own PR: `scripts/check-rules.sh` fails one that also changes
what the harness measures. After it merges, run the current setup again
before you compare it with older numbers.

## Where a result goes

Results go to the results home, `~/.deep-mountain/bench/inkling`, outside the
repo (`python3 deep-mountain/bench/bench.py where`;
[where results live](../deep-mountain/bench/README.md#where-results-live)).

| Place | Holds | Tracked |
|---|---|---|
| `ledger.jsonl` in the results home | One raw row for each speed run | No |
| `gates-NAME.jsonl`, `odd-NAME.jsonl`, `grow-NAME.jsonl`, `refuse-NAME.jsonl`, `kld/` in the results home | Gate, growth, refusal and KLD output, each gate row with its verdict | No |
| `PLAN.md` in the results home | A timestamped log: each window, its steps, each gate's result, and why | No |
| `NEXT.md` | This machine's state, the baseline panel and the queue | No |
| `docs/findings.md` | Each decision with ranges, run counts and a verdict | Yes |
| `docs/production.md` | What production runs now. Rewritten in place each release | Yes |
| `CHANGELOG.md` | One entry for each release | Yes |

A result enters the repo only through a findings PR. A claim that rests on one
run says so. Never paste raw ledger rows into a tracked file or a PR, because
their `argv` holds home directory paths.

## Checking the sources

Run `sh deep-mountain/bench/watch.sh` from the repository's folder. It
reads its pins from `recipe.json` and `bench/settings.json`, prints each
source below against [the pins](production.md#pins), and marks a new
revision `NEW`:

- each Hugging Face repo in the recipe's `weights`: the release
  `thinkingmachines/Inkling-2-Mini` and the drafter
  `incoai/Inkling-2-Mini-DFlash2`
- mlx-serve's latest release, against the recipe's `engine.tag`
- `namp/mlx-serve-inkling2-m1`'s newest commit, against settings'
  `watch.commits`
- the latest releases of `paperniuk/splash` and `incoai/splash`, which have
  no pin
- mlx-serve's commits on `main` since `engine.commit` whose subject matches
  settings' `watch.match`

A new revision of a Hugging Face repo counts only if a file that
`1-install.sh` downloads changed. The repo's `its files` line counts the
files in its manifest (`config/model-source.sha256` or
`config/draft-source.sha256`) whose blob differs between the pin and
`main`. An upstream fix to Inkling, sampling or M1 after the pin goes
into the `NEXT.md` queue before a release ships it. Any MLX pack of
Inkling 2 Mini is a conversion of the release, so build it here from the
release and compare.

## A pin bump

Read the [release notes](https://github.com/ddalcu/mlx-serve/releases) first,
especially anything about Inkling, M1 and M2, or the LaunchAgent's flags.

1. In `scripts/pins.sh`, set `MLX_SERVE_COMMIT` to the commit to build and
   `MLX_SERVE_TAG` to the ref it is on. For a release that is the tag, and
   `git ls-remote https://github.com/ddalcu/mlx-serve.git refs/tags/<tag>`
   gives the commit. For a commit no tag names, as the current pin is,
   `MLX_SERVE_TAG` is the branch; the build folder has to start with it, and
   the convention puts the commit's first 8 hex in the next field
   (`bench/test_recipe.py`).
2. If upstream's `fetch-zig.sh` changed version, set `ZIG_VERSION` and
   `ZIG_SHA256` from [ziglang.org](https://ziglang.org/download/). If
   `fetch-llama.sh` changed, `1-install.sh` stops at the new libllama's
   checksum. Check its release, then set `LLAMA_DYLIB_SHA256` to it.
3. Run `sh scripts/check-patch.sh`. If a patch no longer applies, rebase it on
   the new commit, namp's patch first. Drop each part that upstream now ships.
   Rebasing one changes the patch set, so set `MLX_SERVE_PATCHSET` to the joint
   hash `bench/test_recipe.py` then reports, and treat that as the decision to
   build the engine again.
   namp's last rebase is onto 26.11.4, so this repo carries his patch onto
   each newer tag itself ([namp's patch](findings.md#namps-patch)). When
   namp publishes a newer rebase, compare it with the carried one.
4. Build it beside production with `sh deep-mountain/bench/build.sh NAME`.
   Do not install it yet, because the candidate goes through a window first.
5. Bisect any slowdown with `decode-fwd-ubench` before you reject a bump.
   Upstream can override the LaunchAgent's environment, as 26.11.4 did with
   [the command-buffer split](findings.md#this-repos-patch).
6. Continue at step 3 of [the candidate loop](#the-candidate-loop).

If the bump is rejected, put the old values back in `scripts/pins.sh`.

## Cutting a release

A release is a merge to `main` that changes what production runs:
`scripts/pins.sh`, `patches/`, `recipe.json`'s launch, or the pack. A
docs-only merge is not a release. The user decides when to cut one. The
agent writes the notes and proposes the release after the user reports that
`sudo sh deep-mountain/serve/verify.sh` passed, and creates it only when the
user says to. Tags are `rN`, so they do not look like upstream's `v26.12.2`.

The notes are the release's `CHANGELOG.md` entry, shaped like r1's: the build,
the patches and their SHA-256, the model, the flags, the speed ranges with a
findings link, the quality checks, the accepted trades and the known issues.

1. Rewrite `docs/production.md` for the release (its build, speed panels on
   the installed build, gates, plain step) and date its `CHANGELOG.md` entry,
   in one docs PR. The release is tagged on that PR's merge commit, so the
   tagged tree describes itself. r2's tag predates this step: its tree's
   `production.md` still describes r1.
2. Write the entry to a file outside the repository, such as
   `~/release-notes/rN.md`.
3. Check it. `sh deep-mountain/scripts/check-public.sh --stdin < ~/release-notes/rN.md`
   catches `/Users/` paths, `.ts.net` names, tailnet and LAN addresses and
   email addresses. It cannot know a bare username or machine name (`.local`,
   `.home.arpa`, `user@host` in an ssh line), so read the notes for those.
4. Ask the user. Create the release only when they say to:

   ```sh
   gh release create rN --target <merge-commit-sha> --title "rN, <date>: <one-line summary>" --notes-file ~/release-notes/rN.md --latest
   gh release view rN
   ```

Compare two releases with `git diff r1 r2 -- scripts/pins.sh patches config`.
`release-notes.sh`, to write the entry from the pins, is *(not yet)*.
