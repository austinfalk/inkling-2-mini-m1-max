#!/usr/bin/env python3
"""This repo's own consistency, which deep-mountain's bench harness takes as given: the harness reads recipe.json
and the bench settings and noise without a problem, and they agree with scripts/pins.sh, scripts/lib.sh and the
tracked configs, and the control serves the recipe's launch. No server, no GPU,
standard library only. Run from the repo's top level, deep-mountain at deep-mountain/:

  python3 bench/test_recipe.py
"""
import hashlib, json, os, re, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if not (REPO / "deep-mountain" / "bench" / "bench.py").is_file():
    sys.exit("deep-mountain/ is not checked out: run git submodule update --init")
sys.path.insert(0, str(REPO / "deep-mountain" / "bench"))
# Results go to a scratch folder, never to the real results home.
SCRATCH_OUT = tempfile.TemporaryDirectory()
os.environ["BENCH_OUT"] = SCRATCH_OUT.name
import bench as b  # noqa: E402

b.use(REPO)
RECIPE = json.loads((REPO / "recipe.json").read_text())
SETTINGS = json.loads((REPO / RECIPE["bench"]["settings"]).read_text())
# What the harness adds before the recipe's flags (deep-mountain's production argv).
KEYED = ["--api-key-env", "MLX_SERVE_API_KEY", "--api-key-strict"]


def sh_vars(script, *names):
    """NAME=value lines from sourcing a script of this repo in sh."""
    out = subprocess.run(["sh", "-c", f'. "$1"; printf "%s\\n" {" ".join(f"${n}" for n in names)}', "sh",
                          str(REPO / script)], capture_output=True, text=True, check=True,
                         env=dict(os.environ, LLM_REPO=str(REPO))).stdout
    return dict(zip(names, out.splitlines()))


def sha256(*paths):
    return hashlib.sha256(b"".join((REPO / p).read_bytes() for p in paths)).hexdigest()


def argv_of(flags):
    return [x for f, v in flags.items() for x in ([f] if v is None else [f, v])]


# The harness reads its settings only from model files it finds no problem in: with one, the tests that go through
# it would fail on that alone, so they skip, and test_the_harness_reads_the_model names the problem.
needs_harness = unittest.skipIf(b.PROBLEMS, "the harness found a problem in the model's files")


class Recipe(unittest.TestCase):
    def test_the_harness_reads_the_model(self):
        """recipe.json, the settings and the noise pass the harness's own checks."""
        self.assertEqual(b.PROBLEMS, [])

    @needs_harness
    def test_every_metric_has_a_noise(self):
        """Each noise metric is one the harness scores, and the noise holds at least the metrics the harness scored
        at 2c88eb5. A harness that adds a metric does not fail here: its noise comes after a window measures it.
        Until then compare still judges a new tok/s metric, with LOSS_BAR as its bar, and gives a new mechanism
        metric no verdict."""
        noise = {m for s in b.NOISE_SERIES for m in s["noise"]}
        self.assertEqual(noise - {m for m, _ in b.METRICS}, set(), "noise for metrics the harness does not score")
        self.assertEqual({
            "greedy_med", "t1_med", "t1_tot", "edit_chars_med", "think_med", "think_tot", "thinkdef_med",
            "thinkdef_tot", "c2_aggregate", "c4_aggregate", "p3k_med", "p10k_med", "p30k_med", "follow_p3k_s",
            "follow_p10k_s", "follow_p30k_s", "depth_0", "depth_1", "startup_s", "plain_step_ms", "drafted_per_round",
            "copy_per_round", "plain_share"} - noise, set(), "metrics with no noise")

    def test_bench_holds_no_config_outside_configs(self):
        """A window resolves a step's config against bench/ as well as bench/configs/, and the scope rule watches
        only bench/configs/: outside it, the only JSON tracked under bench/ is the settings and noise the recipe
        names."""
        tracked = subprocess.run(["git", "-C", str(REPO), "ls-files", ":(glob)bench/**/*.json"], capture_output=True,
                                 text=True, check=True).stdout.split()
        self.assertEqual(sorted(f for f in tracked if not f.startswith("bench/configs/")),
                         sorted([RECIPE["bench"]["settings"], RECIPE["bench"]["noise"]]))

    def test_old_rows_read_as_they_ran(self):
        """panel.legacy says how rows from older harnesses read. It never changes: a change relabels those rows."""
        self.assertEqual(SETTINGS["panel"]["legacy"], {
            "name": "inkling-1", "panel_effort": "none",
            "efforts": {"greedy": "minimal", "t1": "minimal", "edit": "minimal", "think": "medium", "thinkdef": None,
                        "conc": "minimal", "prefill": None, "follow": "minimal", "depth": "minimal"}})

    @needs_harness
    def test_control_is_production(self):
        """The tracked control serves the recipe's launch on 127.0.0.1:8001, its log file off."""
        c = b.load(HERE / "configs" / "control.json")
        flags = {**RECIPE["launch"]["args"], "--log-file": "off"}
        self.assertEqual(c["argv"], [os.path.expanduser(SETTINGS["bin"]), "--model",
                                     os.path.expanduser(SETTINGS["pack"]), "--host", "127.0.0.1", "--port", "8001",
                                     *KEYED, *argv_of(flags)])
        self.assertEqual((c["name"], c["env_all"]), ("control", RECIPE["launch"]["env"]))

    def test_tracked_configs_pass(self):
        for f in sorted((HERE / "configs").glob("*.json")):
            with self.subTest(config=f.name):
                self.assertEqual(b.check_config(f), [])

    def test_production_runs_the_pinned_build(self):
        """Settings' bin is a build of the recipe's pin, as deep-mountain/bench/build.sh lays one out and names it.
        The folder's name is what build.sh compiles in as the binary's version (-Dversion) and checks --version
        against, so it is the build's identity, not a label: renaming it would change the binary's bytes.

        build.sh's production path takes any folder under ~/.mlx-serve/builds whose name starts with the recipe's
        tag less a leading `v`, so the rest of the name is free. This asserts that prefix, and that the name carries
        the first 8 hex of the pinned commit, which is how a reader ties the binary to the pin now that the tag is a
        branch and the name holds no patch hash. The patches are tied to the pin elsewhere: check-recipe.py hashes
        each one, and scripts/check-patch.sh applies all of them to the pinned commit in order.

        So a bin left on an older build fails here when the pin moves, and a bin pointed at a build of another
        tag or commit fails too. The pack is the one the recipe names, flat under the model folder the server lists."""
        e = RECIPE["engine"]
        prefix, folder = "~/.mlx-serve/builds/", SETTINGS["bin"]
        self.assertTrue(folder.startswith(prefix) and folder.endswith("/mlx-serve"),
                        f"bin {folder} is not {prefix}BUILD/mlx-serve, as build.sh lays a build out")
        folder = folder[len(prefix):-len("/mlx-serve")]
        self.assertNotIn("/", folder, f"bin names {folder}, not one folder under {prefix}")
        self.assertTrue(folder.startswith(f"{e['tag'].removeprefix('v')}-"),
                        f"build {folder} is not the recipe's {e['tag']}: build.sh refuses to build production there")
        self.assertIn(e["commit"][:8], folder, f"build {folder} does not name the pinned commit {e['commit'][:8]}")
        self.assertEqual(SETTINGS["pack"], f"~/.mlx-serve/models/{RECIPE['weights']['pack']['id']}")

    def test_recipe_agrees_with_the_pins(self):
        """Every pin the recipe carries is scripts/pins.sh's: the engine, its downloads, the release and the drafter;
        the pack's converter pins are this repo's files; and watch.sh checks namp's patch against its pin."""
        p = sh_vars("scripts/pins.sh", "MLX_SERVE_GIT", "MLX_SERVE_TAG", "MLX_SERVE_COMMIT", "ZIG_VERSION",
                    "ZIG_SHA256", "LLAMA_DYLIB_SHA256", "LLM_SOURCE_REPO", "LLM_SOURCE_REVISION", "LLM_DRAFT_REPO",
                    "LLM_DRAFT_REVISION", "NAMP_PATCH_COMMIT")
        e = RECIPE["engine"]
        self.assertEqual((e["git"], e["tag"], e["commit"]),
                         (p["MLX_SERVE_GIT"], p["MLX_SERVE_TAG"], p["MLX_SERVE_COMMIT"]))
        self.assertEqual(e["deps"]["zig"], {"version": p["ZIG_VERSION"], "sha256": p["ZIG_SHA256"]})
        self.assertEqual(e["deps"]["libllama"]["sha256"], p["LLAMA_DYLIB_SHA256"])
        w = RECIPE["weights"]
        for k, pin in (("source", "LLM_SOURCE"), ("draft", "LLM_DRAFT")):
            self.assertEqual(w[k]["ref"], f"{p[pin + '_REPO']}@{p[pin + '_REVISION']}", k)
        convert = w["pack"]["convert"]
        self.assertEqual(convert["requirements_sha256"], sha256(convert["requirements"]))
        self.assertEqual(SETTINGS["watch"]["commits"], {"namp/mlx-serve-inkling2-m1": p["NAMP_PATCH_COMMIT"]})

    @unittest.skipUnless(sys.platform == "darwin", "the reference weights are on the Mac that serves")
    def test_the_reference_holds_the_pinned_release(self):
        """Settings' `reference`, the weights `bench.py kldref` scores against, is a folder that holds the release
        at the pinned revision: every file config/model-source.sha256 names, at the size it names.

        Nothing else in the repo reads that path. `kldref_missing` checks only that the folder is there, and only
        inside a window step that needs a GPU and an mlx-lm python, so until this test a typo in it, or a folder
        emptied or replaced, was first seen by the next KLD run. The pack and the binary have the same kind of
        check in the harness (`missing`, which refuses a config whose bin or pack is absent); this is the
        reference's.

        It reads the path through the harness's own expansion, so a `~` the harness would resolve differently
        fails here too. A null reference is allowed by the settings schema and skips."""
        if SETTINGS["reference"] is None:
            self.skipTest("settings reference is null: kldref has no reference weights")
        ref = b.REFERENCE
        self.assertTrue(ref.is_dir(), f"settings reference {SETTINGS['reference']} is not a folder: {ref}")
        for line in (REPO / "config" / "model-source.sha256").read_text().splitlines():
            if line.startswith("#") or not line.strip():
                continue
            _sha, size, name = line.split(None, 2)
            with self.subTest(file=name):
                f = ref / name
                self.assertTrue(f.is_file(), f"the reference {ref} does not hold {name}")
                self.assertEqual(f.stat().st_size, int(size), f"the reference's {name} is another size")

    @unittest.skipUnless(sys.platform == "darwin", "lib.sh reads the home folder with dscl")
    def test_paths_agree_with_lib(self):
        """The pack and the source tree, whose converter makes it, are the ones 1-install.sh uses."""
        v = sh_vars("scripts/lib.sh", "LLM_MODEL_DIR", "MLX_SERVE_SRC")
        self.assertEqual(v["LLM_MODEL_DIR"], os.path.expanduser(SETTINGS["pack"]))
        self.assertEqual(v["MLX_SERVE_SRC"], os.path.expanduser(SETTINGS["src"]))

    @needs_harness
    def test_edit_targets(self):
        """Each edit names a file of this repo that holds the old name as the edit workload reads it (at the panel's
        edit commit, or as it stands when that is null), only ever as a whole name, and not the new one: the rename
        is unambiguous and changes the file."""
        for path, old, new in SETTINGS["panel"]["edits"]["files"]:
            with self.subTest(path=path):
                src = b.edit_source(path)
                whole = re.findall(rf"(?<![A-Za-z0-9_]){re.escape(old)}(?![A-Za-z0-9_])", src)
                self.assertGreater(len(whole), 1)
                self.assertEqual(len(whole), src.count(old))
                self.assertNotIn(new, src)


if __name__ == "__main__":
    unittest.main()
