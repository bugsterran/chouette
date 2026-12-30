"""The test loader keeps session rows off the machine's Claude settings (compact_eta.SETTINGS_FILE)."""
import os
import subprocess
import sys
import tempfile
import unittest

from tests._load import chouette

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Child: a fake HOME with a real settings.json; an audit hook records every open of a settings file there while row tests run.
_CHILD = r"""
import os, sys, unittest
real = os.path.realpath(os.path.join(os.environ["HOME"], ".claude", "settings"))
hits = []
def _audit(ev, args):
    if ev == "open" and args and isinstance(args[0], (str, bytes)):
        p = os.path.realpath(os.fsdecode(args[0]))
        if p.startswith(real):
            hits.append(p)
sys.addaudithook(_audit)
r = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName("tests.test_now_marks"))
n = len(hits)
open(real + ".json").close()
print("RUN=%d OK=%d HITS=%d AUDIT=%d" % (r.testsRun > 0, r.wasSuccessful(), n, len(hits) - n))
"""


class LoadClaudeSettings(unittest.TestCase):
    def test_settings_file_is_pinned(self):
        ce, home = chouette("compact_eta"), chouette("config").claude_home()
        self.assertNotEqual(os.path.dirname(ce.SETTINGS_FILE), home)
        self.assertFalse(os.path.exists(ce.SETTINGS_FILE))

    def test_row_tests_open_no_live_settings(self):
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, ".claude"))
            with open(os.path.join(home, ".claude", "settings.json"), "w", encoding="utf-8") as f:
                f.write("{}")
            env = {k: v for k, v in os.environ.items() if k not in ("MAILBOX_DIR", "MAILBOX_CONFIG", "CLAUDE_CONFIG_DIR")}
            env.update(HOME=home, USERPROFILE=home)
            r = subprocess.run([sys.executable, "-c", _CHILD], cwd=ROOT, env=env,
                               capture_output=True, text=True, encoding="utf-8", timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            self.assertIn("RUN=1 OK=1 HITS=0 AUDIT=1", r.stdout, r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
