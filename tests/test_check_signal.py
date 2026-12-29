"""scripts/check.sh stopped midway: no evidence row and rc != 0; a finished run writes exactly one row.

Hermetic: check.sh and evidence_rec.py run in a tmp skeleton of stub steps with a fake `node` on PATH that signals the gate.
"""
import json
import os
import shutil
import signal
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASE = "class T(unittest.TestCase):\n    def test_a(self):\n        pass\n"
STUBS = {
    "chouette/a.py": "", "web/js/a.js": "", "scripts/pipeline_check.mjs": "", "scripts/i18n_check.mjs": "",
    "tests/__init__.py": "", "tests/_load.py": "class C:\n    PAGE = 'x' * 20000\n\n\ndef load():\n    return C\n",
    "scripts/leakscan.py": "print('leakscan: 0 hits in 3 shipped files')\n",
    "tests/test_arch.py": "import unittest\n\n\n" + CASE, "tests/test_ext_rollout.py": "import unittest\n\n\n" + CASE,
    "tests/test_demo_data.py": "import unittest\n\n\n" + CASE, "tests/test_open_encoding.py": "import unittest\n\n\n" + CASE,
    "tests/test_i18n_srv1.py": "import unittest\n\n\n" + CASE, "tests/test_warn_en.py": "import unittest\n\n\n" + CASE}
# $T_SIG at the first call: to the gate only (T_WHO=gate) or to the whole process group, as a terminal or a timeout does
NODE = """#!/bin/sh
if [ -n "$T_SIG" ]; then
  if [ "$T_WHO" = gate ]; then kill -"$T_SIG" $PPID; else kill -"$T_SIG" 0; fi
  sleep 1; exit 0
fi
case "$1" in
  *pipeline_check*) echo "pipeline_check: 1 pipelines" ;;
  *i18n_check*) echo "i18n_check: 1 T literals, 1 ko keys" ;;
esac
exit "${T_RC:-0}"
"""


@unittest.skipUnless(os.name == "posix", "POSIX shell script")
class CheckSignalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "repo")
        self.ev = os.path.join(self.tmp, "evidence.jsonl")
        for rel, body in STUBS.items():
            self.write(os.path.join(self.repo, rel), body)
        for f in ("check.sh", "evidence_rec.py"):
            shutil.copy(os.path.join(ROOT, "scripts", f), os.path.join(self.repo, "scripts", f))
        shutil.copy(os.path.join(ROOT, "tests", "run_parallel.py"), os.path.join(self.repo, "tests", "run_parallel.py"))
        os.makedirs(os.path.join(self.repo, "hooks"))
        shutil.copy(os.path.join(ROOT, "hooks", "evf_store.py"), os.path.join(self.repo, "hooks", "evf_store.py"))
        self.write(os.path.join(self.tmp, "bin", "node"), NODE)
        os.chmod(os.path.join(self.tmp, "bin", "node"), 0o755)

    def write(self, p, body):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(body)

    def gate(self, **extra):
        env = dict(os.environ, CHOUETTE_EVIDENCE=self.ev, TMPDIR=self.tmp, GIT_CEILING_DIRECTORIES=self.tmp,
                   PATH=os.path.join(self.tmp, "bin") + os.pathsep + os.environ["PATH"], **extra)
        # ⚠SIGINT reset: a parent started with `&` leaves it ignored, and bash cannot trap a signal ignored at start
        p = subprocess.run(["bash", os.path.join(self.repo, "scripts", "check.sh"), "--fast"], cwd=self.repo, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, encoding="utf-8",
                           start_new_session=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        rows = []
        if os.path.exists(self.ev):
            with open(self.ev, encoding="utf-8") as f:
                rows = [json.loads(x) for x in f]
        return p.returncode, p.stdout, [(r["mode"], r["rc"]) for r in rows]

    def test_pass_writes_one_row(self):
        rc, out, rows = self.gate()
        self.assertEqual((rc, rows), (0, [("fast", 0)]), out)
        self.assertTrue(out.splitlines()[-1].startswith("PASS (fast)"), out)

    def test_fail_writes_one_row(self):
        rc, out, rows = self.gate(T_RC="1")
        self.assertEqual((rc, rows), (1, [("fast", 1)]), out)
        self.assertIn("FAIL (fast) at node", out)

    def dirty(self):
        rc, out, _ = self.gate()
        self.assertEqual(rc, 0, out)
        with open(self.ev, encoding="utf-8") as f:
            return json.loads(f.readlines()[-1])["dirty"]

    def test_failed_git_status_is_null_not_clean(self):
        self.assertIsNone(self.dirty())   # not a git repo: git status fails
        git = ["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
               "-c", "core.hooksPath=/dev/null"]
        for a in (["init", "-q"], ["add", "chouette/a.py"], ["commit", "-q", "-m", "x"]):
            subprocess.run(git + a, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertIs(self.dirty(), False)
        self.write(os.path.join(self.repo, "chouette", "a.py"), "A = 1\n")
        self.assertIs(self.dirty(), True)

    def test_signal_writes_no_row(self):
        for sig, want in (("TERM", 143), ("INT", 130), ("HUP", 129)):
            for who in ("gate", "group"):
                with self.subTest(sig=sig, who=who):
                    rc, out, rows = self.gate(T_SIG=sig, T_WHO=who)
                    self.assertEqual((rc, rows), (want, []), out)
                    self.assertNotIn("PASS (", out)
                    self.assertNotIn("FAIL (", out)

    def test_exit_without_verdict_is_not_a_pass(self):
        """A step that ends the script with rc 0 before the PASS line: rc 1, no row."""
        p = os.path.join(self.repo, "scripts", "check.sh")
        with open(p, encoding="utf-8") as f:
            s = f.read()
        self.assertEqual(s.count("\n# 3. bash -n\n"), 1)
        self.write(p, s.replace("\n# 3. bash -n\n", "\nexit 0\n"))
        rc, out, rows = self.gate()
        self.assertEqual((rc, rows), (1, []), out)


if __name__ == "__main__":
    unittest.main()
