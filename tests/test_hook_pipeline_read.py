"""Pipeline hooks never open a pipeline file that is not a regular file (a cloned repo can link one to a device)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from tests._load import ROOT

HOOKS = os.path.join(ROOT, "hooks")
# Every reader of <proj>/.claude/pipelines/<name>.json, in one child process: a blocked open shows as the timeout.
CODE = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
p, n = os.path.realpath(sys.argv[2]), "x"
import plf_base, plf_store, plf_strict, plf_ledger, pl_guard, pipelines_brief as B
plf_ledger._code_dirs = lambda: [p]
print(json.dumps([plf_store._stages(p, n) is not None, plf_strict._strict(p), "u1" in plf_strict._strict_why(p, [n]),
                  plf_strict._readonly(p, n), plf_ledger._builtin(p, n), pl_guard.guards_of(p, n) is not None,
                  B._strict(p), len(B._content_key([p]))]))
"""
GOOD = {"use": "u1", "readonly": True, "builtin": True, "guards": {"maxLoopBacks": 2}, "enforce": "writes",
        "stages": [{"title": "s1"}]}


class PipelineRead(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.d = os.path.join(self.td.name, ".claude", "pipelines")
        os.makedirs(self.d)

    def run_all(self):
        r = subprocess.run([sys.executable, "-c", CODE, HOOKS, self.td.name], capture_output=True, encoding="utf-8", timeout=30,
                           env=dict(os.environ, MAILBOX_DIR=self.td.name))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def put(self, make):
        for n in ("x.json", "_policy.json"):
            make(os.path.join(self.d, n))

    def test_regular_file_is_read(self):
        def make(p):
            with open(p, "w", encoding="utf-8") as f:
                json.dump(GOOD, f)
        self.put(make)
        self.assertEqual(self.run_all()[:7], [True] * 7)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFOs are POSIX only")
    def test_fifo_is_not_opened(self):
        self.put(os.mkfifo)
        self.assertEqual(self.run_all()[:7], [False] * 7)

    @unittest.skipUnless(os.path.exists("/dev/zero"), "no /dev/zero")
    def test_device_link_is_not_read(self):
        self.put(lambda p: os.symlink("/dev/zero", p))
        self.assertEqual(self.run_all()[:7], [False] * 7)

    def test_oversized_file_is_refused(self):
        def make(p):
            with open(p, "w", encoding="utf-8") as f:
                json.dump(dict(GOOD, pad="x" * (1 << 20)), f)
        self.put(make)
        self.assertEqual(self.run_all()[:7], [False] * 7)


if __name__ == "__main__":
    unittest.main()
