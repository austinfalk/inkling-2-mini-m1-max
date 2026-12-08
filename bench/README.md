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

Run the harness from the repository's folder:

```sh
python3 deep-mountain/bench/bench.py check bench/configs/control.json
python3 deep-mountain/bench/bench.py where
```

Results go to the results home, `~/.mlx-serve/bench/inkling`, outside the
repo.
