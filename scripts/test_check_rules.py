#!/usr/bin/env python3
"""check-rules.sh's PR scope rule: a branch that moves the deep-mountain pointer, the harness, fails when it also
changes what the harness measures, and passes otherwise. Each test builds a scratch git repo holding check-rules.sh
and a small model (recipe.json, its bench settings and noise, a patch), commits a base and a branch on it, and runs
the script against the base. Standard library and git only.

  python3 scripts/test_check_rules.py
"""
import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path

RULES = Path(__file__).resolve().parent / "check-rules.sh"
DM_A, DM_B = "a" * 40, "b" * 40  # two deep-mountain commits: a gitlink needs no object behind it
OK = "ok   rules: key handling, launchd helpers, GPU lock, harness PR scope\n"
RECIPE = {"engine": {"tag": "v1", "patches": [{"path": "patches/a.patch"}]}, "weights": {"pack": {"id": "p"}},
          "launch": {"args": {"--ctx-size": "4096"}, "env": {}}, "launch_sha256": "1" * 64,
          "bench": {"series": "m", "noise": "bench/noise.json", "settings": "bench/settings.json"},
          "evidence": {"release": "r6"}}
SETTINGS = {"model": "m", "port": 8001, "bin": "~/builds/1-aaaaaaaa/mlx-serve", "pack": "~/models/p", "src": "~/src",
            "reference": None, "python": {"tokenizer": "~/venv/bin/python"},
            "panel": {"name": "p-1", "edits": {"commit": None}}, "watch": {"match": "fix"}}
NOISE = {"source": "s", "series": [{"key": {"model": ["p"], "harness": ["c1"]}, "noise": {"greedy_med": 0.018},
                                    "windows": ["w1", "w2"], "source": "s", "confound": None}]}


class Scope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        (self.repo / "scripts").mkdir()
        shutil.copy(RULES, self.repo / "scripts" / "check-rules.sh")
        self.git("add", "scripts")
        self.write("patches/a.patch", "a\n")
        self.json("recipe.json", RECIPE)
        self.json("bench/settings.json", SETTINGS)
        self.json("bench/noise.json", NOISE)
        self.pointer(DM_A)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       check=True, capture_output=True)

    def write(self, path, text):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)
        self.git("add", path)

    def json(self, path, value, indent=2):
        self.write(path, json.dumps(value, indent=indent))

    def edit(self, path, change):
        """Rewrite a JSON file with change(value) applied in place."""
        value = json.loads((self.repo / path).read_text())
        change(value)
        self.json(path, value)

    def pointer(self, sha):
        self.git("update-index", "--add", "--cacheinfo", f"160000,{sha},deep-mountain")

    def branch(self):
        """Commit the base on main and start a branch from it."""
        self.git("commit", "-q", "-m", "base")
        self.git("switch", "-q", "-c", "branch")

    def rules(self, *changes, base="main", path=None):
        """Commit the branch's changes and run the rules against base, with path first on PATH: (exit code, out)."""
        for change in changes:
            change()
        self.git("commit", "-q", "--allow-empty", "-m", "branch")
        env = dict(os.environ, PATH=f"{path}:{os.environ['PATH']}") if path else None
        r = subprocess.run(["sh", "scripts/check-rules.sh", base], cwd=self.repo, capture_output=True, text=True,
                           env=env)
        return r.returncode, r.stdout

    def move(self):
        self.pointer(DM_B)

    def assertFails(self, result, *texts):
        code, out = result
        self.assertEqual(code, 1, out)
        for text in texts:
            self.assertIn(text, out)

    def test_a_pointer_move_alone_passes(self):
        self.branch()
        self.assertEqual(self.rules(self.move), (0, OK))

    def test_a_pointer_move_with_a_patch_fails(self):
        self.branch()
        self.assertFails(self.rules(self.move, lambda: self.write("patches/a.patch", "b\n")),
                         "pointer moves with what it measures (patches/a.patch): open them as two PRs")

    def test_submodule_ignore_settings_do_not_hide_the_pointer(self):
        """git diff leaves the pointer out under ignore = all and diff.ignoreSubmodules; the rule still sees it."""
        self.write(".gitmodules", '[submodule "deep-mountain"]\n\tpath = deep-mountain\n\turl = ../dm.git\n'
                                  "\tignore = all\n")
        self.git("config", "diff.ignoreSubmodules", "all")
        self.branch()
        self.assertFails(self.rules(self.move, lambda: self.write("patches/a.patch", "b\n")), "patches/a.patch")

    def test_a_pointer_move_with_a_config_fails(self):
        self.branch()
        self.assertFails(self.rules(self.move, lambda: self.write("bench/configs/c.json", "{}\n")),
                         "bench/configs/c.json")

    def test_a_pointer_move_with_the_launch_agent_template_fails(self):
        self.write("config/com.llmserver.mlx-serve.plist", "<plist/>\n")
        self.branch()
        self.assertFails(self.rules(self.move, lambda: self.write("config/com.llmserver.mlx-serve.plist", "<x/>\n")),
                         "config/com.llmserver.mlx-serve.plist")

    def test_a_pointer_move_with_a_new_engine_weights_or_launch_fails(self):
        """Their values count, whatever launch_sha256 says."""
        self.branch()
        for part, value in (("engine", {"tag": "v2"}), ("weights", {"pack": {"id": "q"}}),
                            ("launch", {"args": {"--ctx-size": "8192"}, "env": {}})):
            with self.subTest(part=part):
                self.git("switch", "-q", "-C", "branch", "main")
                self.assertFails(self.rules(self.move, lambda: self.edit(
                    "recipe.json", lambda r: r.update({part: value}))), "recipe.json")

    def test_a_pointer_move_with_a_minified_recipe_passes(self):
        """The same values in another layout, with a stale launch_sha256 and new evidence, change nothing measured."""
        self.branch()
        self.assertEqual(self.rules(self.move, lambda: self.json(
            "recipe.json", dict(RECIPE, launch_sha256="2" * 64, evidence={"release": "r7"}), indent=None)), (0, OK))

    def test_a_pointer_move_with_a_settings_panel_change_fails(self):
        self.branch()
        self.assertFails(self.rules(self.move, lambda: self.edit(
            "bench/settings.json", lambda s: s["panel"]["edits"].update(commit="355ab4e"))), "bench/settings.json")

    def test_a_pointer_move_with_new_pins_and_paths_passes(self):
        def repin(s):
            s.update(bin="~/builds/2-bbbbbbbb/mlx-serve", pack="~/models/q", src="~/src2", reference="~/ref",
                     python={"tokenizer": "~/venv2/bin/python"}, watch={"match": "m1"})
        self.branch()
        self.assertEqual(self.rules(self.move, lambda: self.edit("bench/settings.json", repin)), (0, OK))

    def test_a_pin_bump_passes(self):
        """A new tag and patch, and the bin they build, under the same pointer."""
        def bump():
            self.write("patches/a.patch", "b\n")
            self.edit("recipe.json", lambda r: r["engine"].update(tag="v2"))
            self.edit("bench/settings.json", lambda s: s.update(bin="~/builds/2-bbbbbbbb/mlx-serve"))
        self.branch()
        self.assertEqual(self.rules(bump), (0, OK))

    def test_a_pointer_move_with_a_harness_appended_to_the_noise_passes(self):
        self.branch()
        self.assertEqual(self.rules(self.move, lambda: self.edit(
            "bench/noise.json", lambda n: n["series"][0]["key"]["harness"].append("c2"))), (0, OK))

    def test_a_pointer_move_with_a_harness_replaced_in_the_noise_fails(self):
        self.branch()
        self.assertFails(self.rules(self.move, lambda: self.edit(
            "bench/noise.json", lambda n: n["series"][0]["key"].update(harness=["c2"]))), "bench/noise.json")

    def test_a_pointer_move_with_a_new_noise_value_fails(self):
        self.branch()
        self.assertFails(self.rules(self.move, lambda: self.edit(
            "bench/noise.json", lambda n: n["series"][0]["noise"].update(greedy_med=0.02))), "bench/noise.json")

    def test_the_branch_that_adds_the_pointer_passes(self):
        self.git("rm", "-q", "--cached", "deep-mountain")
        self.branch()
        self.assertEqual(self.rules(lambda: self.pointer(DM_A), lambda: self.write("patches/a.patch", "b\n")),
                         (0, OK))

    def test_a_change_on_main_after_the_fork_does_not_count(self):
        """The rule reads the branch's changes since its merge base, not what main gained since."""
        self.branch()
        self.git("switch", "-q", "main")
        self.write("patches/a.patch", "b\n")
        self.git("commit", "-q", "-m", "main moves on")
        self.git("switch", "-q", "branch")
        self.assertEqual(self.rules(self.move), (0, OK))

    def test_a_bad_base_fails(self):
        self.branch()
        self.assertFails(self.rules(self.move, base="no-such-branch"), "BASE no-such-branch is not a commit")

    def test_a_base_with_no_merge_base_fails(self):
        self.branch()
        self.git("switch", "-q", "--orphan", "other")
        self.git("commit", "-q", "--allow-empty", "-m", "unrelated")
        self.git("switch", "-q", "branch")
        self.assertFails(self.rules(self.move, base="other"), "BASE other and HEAD have no merge base")

    def test_a_failing_python3_fails(self):
        stub = Path(self.tmp.name + "-bin")
        stub.mkdir()
        self.addCleanup(shutil.rmtree, stub)
        (stub / "python3").write_text("#!/bin/sh\nexit 127\n")
        (stub / "python3").chmod(0o755)
        self.branch()
        self.assertFails(self.rules(self.move, path=stub), "python3 exited 127")


if __name__ == "__main__":
    unittest.main()
