#!/usr/bin/env python3
"""check-rules.sh's PR scope rule: a branch that moves the deep-mountain pointer, the harness, fails when it also
changes what the harness measures, and passes otherwise. Each test builds a scratch git repo holding check-rules.sh,
commits a base and a branch on it, and runs the script against the base. Standard library and git only.

  python3 scripts/test_check_rules.py
"""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path

RULES = Path(__file__).resolve().parent / "check-rules.sh"
DM_A, DM_B = "a" * 40, "b" * 40  # two deep-mountain commits: a gitlink needs no object behind it


class Scope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        (self.repo / "scripts").mkdir()
        shutil.copy(RULES, self.repo / "scripts" / "check-rules.sh")
        self.git("add", "scripts")
        self.write("patches/a.patch", "a\n")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{DM_A},deep-mountain")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       check=True, capture_output=True)

    def write(self, path, text):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)
        self.git("add", path)

    def recipe(self, launch_sha256, release="r6"):
        self.write("recipe.json", json.dumps({"launch_sha256": launch_sha256, "evidence": {"release": release}}))

    def branch(self):
        """Commit the base on main and start a branch from it."""
        self.git("commit", "-q", "-m", "base")
        self.git("switch", "-q", "-c", "branch")

    def rules(self, *changes):
        """Commit the branch's changes and run the rules against main: (exit code, output)."""
        for change in changes:
            change()
        self.git("commit", "-q", "--allow-empty", "-m", "branch")
        r = subprocess.run(["sh", "scripts/check-rules.sh", "main"], cwd=self.repo, capture_output=True, text=True)
        return r.returncode, r.stdout

    def move_pointer(self):
        self.git("update-index", "--cacheinfo", f"160000,{DM_B},deep-mountain")

    def test_a_pointer_move_alone_passes(self):
        self.recipe("1" * 64)
        self.branch()
        self.assertEqual(self.rules(self.move_pointer), (0, "ok   rules: key handling, launchd helpers, GPU lock, "
                                                             "harness PR scope\n"))

    def test_a_pointer_move_with_a_patch_fails(self):
        self.branch()
        code, out = self.rules(self.move_pointer, lambda: self.write("patches/a.patch", "b\n"))
        self.assertEqual(code, 1)
        self.assertIn("patches/a.patch", out)

    def test_a_pointer_move_with_a_new_launch_fails(self):
        self.recipe("1" * 64)
        self.branch()
        code, out = self.rules(self.move_pointer, lambda: self.recipe("2" * 64))
        self.assertEqual(code, 1)
        self.assertIn("recipe.json", out)

    def test_a_pointer_move_with_new_evidence_passes(self):
        """Only the recipe's engine, weights and launch, which launch_sha256 hashes, are what the harness measures."""
        self.recipe("1" * 64)
        self.branch()
        self.assertEqual(self.rules(self.move_pointer, lambda: self.recipe("1" * 64, release="r7"))[0], 0)

    def test_a_new_launch_alone_passes(self):
        self.recipe("1" * 64)
        self.branch()
        self.assertEqual(self.rules(lambda: self.recipe("2" * 64))[0], 0)

    def test_a_recipe_new_since_the_base_passes(self):
        """The branch that adds the submodule and the recipe together describes what production already runs."""
        self.branch()
        self.assertEqual(self.rules(self.move_pointer, lambda: self.recipe("1" * 64))[0], 0)


if __name__ == "__main__":
    unittest.main()
