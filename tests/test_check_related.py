"""scripts/check.sh --fast step «related»: unit tests that name a changed file run before the full gate.

Hermetic: check.sh and run_parallel.py run in a tmp git repo of stub steps (the skeleton of test_check_signal).
"""
import os
import shutil
import subprocess
import tempfile
import unittest

from tests.test_check_signal import NODE, STUBS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RED = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_w(self):\n        self.fail('red')\n"


@unittest.skipUnless(os.name == "posix" and shutil.which("git"), "POSIX shell script; needs git")
class CheckRelatedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "repo")
        for rel, body in STUBS.items():
            self.write(rel, body)
        self.write("chouette/widget.py", "")
        self.write("tests/test_uses.py", '"""chouette/widget.py."""\n' + RED)
        self.write("tests/test_other.py", '"""another part."""\n' + RED)
        for rel in ("scripts/check.sh", "tests/run_parallel.py"):
            shutil.copy(os.path.join(ROOT, rel), os.path.join(self.repo, rel))
        self.write("../bin/node", NODE)
        os.chmod(os.path.join(self.tmp, "bin", "node"), 0o755)
        self.env = dict(os.environ, CHOUETTE_EVIDENCE=os.path.join(self.tmp, "ev.jsonl"), TMPDIR=self.tmp,
                        PATH=os.path.join(self.tmp, "bin") + os.pathsep + os.environ["PATH"],
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for k in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "TESTS_JOBS"):   # set inside a commit hook
            self.env.pop(k, None)
        self.git("init", "-q")
        self.commit()

    def write(self, rel, body):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(body)

    def git(self, *a):
        subprocess.run(["git"] + list(a), cwd=self.repo, env=self.env, check=True, stdout=subprocess.DEVNULL)

    def commit(self):
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x")

    def fast(self):
        p = subprocess.run(["bash", "scripts/check.sh", "--fast"], cwd=self.repo, env=self.env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=60, encoding="utf-8")
        return p.returncode, p.stdout

    def test_a_red_test_that_names_the_changed_file_fails(self):
        self.write("chouette/widget.py", "X = 1\n")
        rc, out = self.fast()
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL: test_w (tests.test_uses.T", out)
        self.assertNotIn("test_other", out)

    def test_clean_tree_is_skipped(self):
        rc, out = self.fast()
        self.assertEqual(rc, 0, out)
        self.assertIn("skipped (no test names a changed file)", out)

    def test_a_committed_break_fails_on_a_clean_tree(self):
        self.git("update-ref", "refs/remotes/origin/HEAD", "HEAD")   # older base: test_other is changed after it
        self.write("tests/test_other.py", '"""more."""\n' + RED)
        self.commit()
        self.git("update-ref", "refs/remotes/origin/dev", "HEAD")    # the nearest base wins
        self.write("chouette/widget.py", "X = 1\n")
        self.commit()
        rc, out = self.fast()
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL: test_w (tests.test_uses.T", out)
        self.assertNotIn("test_other", out)

    def test_a_dirty_tree_does_not_rerun_committed_changes(self):
        self.git("update-ref", "refs/remotes/origin/dev", "HEAD")
        self.write("chouette/widget.py", "X = 1\n")
        self.commit()
        self.write("notes.txt", "x")
        rc, out = self.fast()
        self.assertEqual(rc, 0, out)
        self.assertIn("skipped (no test names a changed file)", out)

    def changed(self, rel):
        """--fast with `rel` as the only change."""
        self.write(rel, "")
        try:
            return self.fast()
        finally:
            os.remove(os.path.join(self.repo, rel))

    def test_mcp_web_and_plugins_files_run_the_tests_that_name_them(self):
        self.write("tests/test_named.py", '"""gadget."""\n' + RED)
        self.commit()
        for rel in ("mcp/gadget.py", "web/gadget.js", "plugins/p/scripts/gadget.py"):
            with self.subTest(rel):
                rc, out = self.changed(rel)
                self.assertEqual(rc, 1, out)
                self.assertIn("FAIL: test_w (tests.test_named.T", out)
        rc, out = self.changed("plugin/mcp/gadget.py")   # a byte copy: its source is what names the tests
        self.assertEqual(rc, 0, out)

    def test_data_folders_run_their_own_test(self):
        own = {"docs/verdicts/x.md": "test_verdict_guide", "features/x.json": "test_features",
               "tests/fixtures/adapters/pi/x.jsonl": "test_adapter_contract"}
        for t in own.values():
            self.write("tests/%s.py" % t, RED)
        self.commit()
        for rel, t in own.items():
            with self.subTest(rel):
                rc, out = self.changed(rel)
                self.assertEqual(rc, 1, out)
                self.assertEqual(out.count("FAIL: test_w ("), 1, out)
                self.assertIn("FAIL: test_w (tests.%s.T" % t, out)

    def test_a_document_runs_the_document_tests(self):
        own = ("no_hangul_docs", "docs_paste", "extending_docs", "no_old_name", "review_templates", "git_rule7_doc")
        for t in own:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "tests", "test_%s.py" % t)), t)   # a renamed test would be skipped silently
            self.write("tests/test_%s.py" % t, RED)
        self.commit()
        for rel in ("README.md", "docs/dev/traps/x.md"):
            with self.subTest(rel):
                rc, out = self.changed(rel)
                self.assertEqual(rc, 1, out)
                self.assertEqual(out.count("FAIL: test_w ("), len(own), out)

    def test_a_new_test_file_runs_itself(self):
        self.write("tests/test_new.py", RED.replace("self.fail('red')", "pass"))
        rc, out = self.fast()
        self.assertEqual(rc, 0, out)
        self.assertIn("1 tests in 1 files", out)


if __name__ == "__main__":
    unittest.main()
