"""Tests started from a git hook must not inherit the variables git points at the repo being committed (tests/__init__.py)."""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HookGitEnv(unittest.TestCase):
    def test_hook_variables_are_dropped(self):
        names = subprocess.run(["git", "rev-parse", "--local-env-vars"], cwd=ROOT, stdout=subprocess.PIPE, check=True).stdout.decode().split()
        self.assertIn("GIT_INDEX_FILE", names)
        env = dict(os.environ, **{n: "x" for n in names})   # any value: only presence counts
        r = subprocess.run([sys.executable, "-c", "import os, tests; print([n for n in %r if n in os.environ])" % names],
                           cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((r.returncode, r.stdout.decode().strip()), (0, "[]"), r.stderr.decode()[-500:])


if __name__ == "__main__":
    unittest.main()
