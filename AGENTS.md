# Working in this repo

Scripts and a guide for a private model server on an M1 Max with 64 GB:
[mlx-serve](https://github.com/ddalcu/mlx-serve) with two patches, serving
Inkling 2 Mini Uncensored behind `tailscale serve` to OpenCode and pi.
On a client machine, follow [docs/clients.md](docs/clients.md) instead.

## The goal

Inkling 2 Mini, in MLX weights, decoding on this M1 Max as fast as its
memory bandwidth and KV cache allow, with speculative decoding on, for agent
clients. The engine, the patches and the model each change only when a
measurement shows the change gets closer. Serve MLX weights only, and never
serve a GGUF. [The current gap](docs/production.md#distance-to-the-goal)
names the next lever.

## Read first

1. `NEXT.md`, if it exists: this machine's state and queue. Untracked.
2. [Tried and rejected](docs/findings.md#tried-and-rejected). Do not repeat
   an entry unless its "Reopen if" condition holds.
3. [The candidate loop](docs/improving.md#the-candidate-loop). Run
   `sh bench/watch.sh` at the start of each session.

## Rules no check can catch

- **Never print the API key or the Hugging Face token** in a command you
  run, and never put either on a command line. Pass the key to curl with
  `curl_hdr` from `lib.sh`. One printed key had to be replaced.
- **You have no sudo.** Give the user each root command with its expected
  output, and say which steps you did not run.
- **Branch and open a PR. Never push to `main`.** The user merges on GitHub.
- **Measure before you change a setting**, with `bench/` and
  [the keep rule](bench/README.md#the-method), or with upstream's numbers
  when they cover this Mac. Declare a candidate's `targets` first. A GPU job
  you write yourself takes `~/.mlx-serve/window.lock` first.
- **Write the trade down before the PR opens**, and observe directly what a
  candidate claims to change, not only speed. Bisect a slow pin bump before
  you reject it.
- **Read a microbenchmark gap only above an A/A pair** of the production
  kernel, with three to five arms a process rotated each round. Count
  dispatches and price an empty one before you blame a kernel.
- **No client workarounds.** When a client fails, check upstream. Do not
  rewrite requests or add a proxy.
- **The user decides when to release.** Propose notes and name open PRs
  that belong in it ([cutting a release](docs/improving.md#cutting-a-release)).
  Pipe the notes through `sh scripts/check-public.sh --stdin`: CI does not
  see them.
- **Scripts are idempotent and check their own result.** A script that stops
  the endpoint says so and prints how to recover. Every download is checked
  against a pin.

## Before each commit

```sh
sh scripts/check.sh main
```

It runs what CI runs: shellcheck, the harness tests, the patch check, the
public scan, the key and launchd lints, and the commit-message scan.
