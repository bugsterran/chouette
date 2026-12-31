"""watch.sh: the data folder it resolves (MAILBOX_DIR, else the old name MAILBOX_HOME) reaches monitor_stream.py as MAILBOX_DIR."""
import os
import shutil
import subprocess
import tempfile
import unittest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "watch.sh")


# ⚠Windows "bash" on PATH can resolve to WSL; watch.sh is POSIX-shell only.
@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "POSIX shell script; bash installed")
class WatchSh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = os.path.join(self.tmp, "bin")
        for d in ("bin", "old", "new", os.path.join("home", ".mailbox-mcp")):
            os.makedirs(os.path.join(self.tmp, d))
        stub = os.path.join(self.bin, "python3")     # stands in for the watcher: prints the folder it would read
        with open(stub, "w", encoding="utf-8") as f:
            f.write('#!/bin/sh\necho "DIR=${MAILBOX_DIR-unset}"\n')
        os.chmod(stub, 0o700)

    def run_watch(self, **over):
        env = {k: v for k, v in os.environ.items() if not k.startswith("MAILBOX_")}
        env.update(over, HOME=os.path.join(self.tmp, "home"), PATH=self.bin + os.pathsep + env.get("PATH", ""))
        r = subprocess.run(["bash", SRC, "tester"], env=env, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout.splitlines()[-1]

    def test_old_name_reaches_the_watcher(self):
        old = os.path.join(self.tmp, "old")
        self.assertEqual(self.run_watch(MAILBOX_HOME=old), "DIR=" + old)
        self.assertTrue(os.path.exists(os.path.join(old, ".watch-tester.pid")))    # lock and stream use one folder

    def test_mailbox_dir_wins_and_default(self):
        new = os.path.join(self.tmp, "new")
        self.assertEqual(self.run_watch(MAILBOX_DIR=new, MAILBOX_HOME=os.path.join(self.tmp, "old")), "DIR=" + new)
        self.assertEqual(self.run_watch(), "DIR=" + os.path.join(self.tmp, "home", ".mailbox-mcp"))


if __name__ == "__main__":
    unittest.main()
