#!/usr/bin/env python3
"""This repo's own consistency, which deep-mountain's bench harness takes as given: the harness reads recipe.json
and the bench settings and noise without a problem, and they agree with scripts/pins.sh, scripts/lib.sh, the
LaunchAgent template and the tracked configs, and the control serves what production serves. No server, no GPU,
standard library only. Run from the repo's top level, deep-mountain at deep-mountain/:

  python3 bench/test_recipe.py
"""
import hashlib, json, os, plistlib, re, subprocess, sys, tempfile, unittest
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
PLIST = REPO / "config" / "com.llmserver.mlx-serve.plist"
# What the harness adds before the recipe's flags (deep-mountain's production argv), as the LaunchAgent has them.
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


def body(script, function):
    """A shell function's body in a script of this repo, each line's leading whitespace stripped."""
    lines = (REPO / script).read_text().splitlines()
    start = lines.index(f"{function}() {{") + 1
    return [line.lstrip() for line in lines[start:lines.index("}", start)]]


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

    def test_production_lays_out_its_build_as_the_harness_does(self):
        """1-install.sh lays out production with lib.sh's lay_out_build, and deep-mountain's build.sh lays out
        candidates with its own copy: the two bodies match, so production is built as its candidate was."""
        ours, theirs = body("scripts/lib.sh", "lay_out_build"), body("deep-mountain/bench/build.sh", "lay_out_build")
        self.assertEqual(ours, theirs, "lay_out_build in scripts/lib.sh differs from deep-mountain/bench/build.sh: "
                         "change it in the deep-mountain repo first, then copy its body into this repo's lib.sh")

    def test_the_launch_agent_serves_the_recipe(self):
        """Production, the LaunchAgent 3-services.sh installs from this template, runs the recipe's launch: the
        binary, its model, host and port, the key from the environment, then the recipe's flags in order, with the
        recipe's environment."""
        pl = plistlib.loads(PLIST.read_bytes())
        self.assertEqual(pl["ProgramArguments"][4:], ["@MLX_SERVE_BIN@", "--model", "@LLM_MODEL_DIR@", "--host",
                                                      "127.0.0.1", "--port", "@LLM_PORT@", *KEYED,
                                                      *argv_of(RECIPE["launch"]["args"])])
        self.assertEqual(pl["EnvironmentVariables"], RECIPE["launch"]["env"])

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
        """The production binary is the folder 1-install.sh builds the recipe's tag and patches in: the tag, then the
        first 8 hex of the patches' sha256 in order. The pack is the one the recipe names."""
        e = RECIPE["engine"]
        build = f"{e['tag'][1:]}-inkling2-m1-{sha256(*(p['path'] for p in e['patches']))[:8]}"
        self.assertEqual(SETTINGS["bin"], f"~/.mlx-serve/builds/{build}/mlx-serve")
        self.assertEqual(SETTINGS["pack"], f"~/.mlx-serve/models/local/{RECIPE['weights']['pack']['id']}")

    def test_recipe_agrees_with_the_pins(self):
        """Every pin the recipe carries is scripts/pins.sh's: the engine, its downloads, the release, the adapter and
        the drafter; the pack's converter pins are this repo's files; and watch.sh checks namp's patch against its
        pin."""
        p = sh_vars("scripts/pins.sh", "MLX_SERVE_GIT", "MLX_SERVE_TAG", "MLX_SERVE_COMMIT", "ZIG_VERSION",
                    "ZIG_SHA256", "LLAMA_DYLIB_SHA256", "LLM_SOURCE_REPO", "LLM_SOURCE_REVISION", "LLM_ADAPTER_REPO",
                    "LLM_ADAPTER_REVISION", "LLM_DRAFT_REPO", "LLM_DRAFT_REVISION", "NAMP_PATCH_COMMIT")
        e = RECIPE["engine"]
        self.assertEqual((e["git"], e["tag"], e["commit"]),
                         (p["MLX_SERVE_GIT"], p["MLX_SERVE_TAG"], p["MLX_SERVE_COMMIT"]))
        self.assertEqual(e["deps"]["zig"], {"version": p["ZIG_VERSION"], "sha256": p["ZIG_SHA256"]})
        self.assertEqual(e["deps"]["libllama"]["sha256"], p["LLAMA_DYLIB_SHA256"])
        w = RECIPE["weights"]
        for k, pin in (("source", "LLM_SOURCE"), ("adapter", "LLM_ADAPTER"), ("draft", "LLM_DRAFT")):
            self.assertEqual(w[k]["ref"], f"{p[pin + '_REPO']}@{p[pin + '_REVISION']}", k)
        convert = w["pack"]["convert"]
        self.assertEqual(convert["requirements_sha256"], sha256(convert["requirements"]))
        self.assertEqual(convert["merge_sha256"], sha256(convert["merge"]))
        self.assertEqual(SETTINGS["watch"]["commits"], {"namp/mlx-serve-inkling2-m1": p["NAMP_PATCH_COMMIT"]})

    @unittest.skipUnless(sys.platform == "darwin", "lib.sh reads the home folder with dscl")
    def test_paths_agree_with_lib(self):
        """The production binary and pack, the patches in the order they apply, the corpus's source tree and the lock
        are the ones lib.sh's scripts use."""
        v = sh_vars("scripts/lib.sh", "MLX_SERVE_BIN", "LLM_MODEL_DIR", "PATCH", "SPEED_PATCH", "MLX_SERVE_SRC",
                    "GPU_LOCK")
        self.assertEqual(v["MLX_SERVE_BIN"], os.path.expanduser(SETTINGS["bin"]))
        self.assertEqual(v["LLM_MODEL_DIR"], os.path.expanduser(SETTINGS["pack"]))
        self.assertEqual([v["PATCH"], v["SPEED_PATCH"]], [str(REPO / p["path"]) for p in RECIPE["engine"]["patches"]])
        self.assertEqual(v["MLX_SERVE_SRC"], os.path.expanduser(SETTINGS["src"]))
        self.assertEqual(v["GPU_LOCK"], str(b.LOCK))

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
