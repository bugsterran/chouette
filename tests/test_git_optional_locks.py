"""Viewer git calls never write the watched repo (GIT_OPTIONAL_LOCKS=0), and structure tar/plain errors are not cached.
Real git only in a temp repo; subprocess/disk cache faked elsewhere."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import unittest.mock

from tests._load import chouette

gi = chouette("gitinfo")
ss = chouette("structure_snap")
rail = chouette("git_rail")


class GitEnv(unittest.TestCase):
    def test_git_env_sets_flag(self):
        self.assertEqual(gi.git_env()["GIT_OPTIONAL_LOCKS"], "0")

    def test_git_run_passes_env(self):
        seen = {}
        saved = gi.subprocess.run

        def fake(cmd, **kw):
            seen.update(kw)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        gi.subprocess.run = fake
        try:
            gi._git_run("/nonexistent", ["status"], 1)
        finally:
            gi.subprocess.run = saved
        self.assertEqual(seen["env"]["GIT_OPTIONAL_LOCKS"], "0")


@unittest.skipUnless(shutil.which("git"), "git not installed")
class StatusLeavesIndexAlone(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        d = self.td.name
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        for c in (["init", "-q"], ["add", "a.txt"], ["commit", "-qm", "x"]):
            if c[0] == "add":
                with open(os.path.join(d, "a.txt"), "w", encoding="utf-8") as f:
                    f.write("a\n")
            subprocess.run(["git", "-C", d] + c, check=True, env=env, capture_output=True)
        self.idx = os.path.join(d, ".git", "index")
        old = time.time() - 100
        os.utime(self.idx, (old, old))
        os.utime(os.path.join(d, "a.txt"), (old + 50, old + 50))   # stat-dirty, content unchanged
        gi._git_cache.pop(d, None)

    def tearDown(self):
        gi._git_cache.pop(self.td.name, None)
        self.td.cleanup()

    def test_git_state_does_not_touch_index(self):
        before = os.stat(self.idx).st_mtime_ns
        gi._git_state(self.td.name, ttl=0)
        self.assertEqual(os.stat(self.idx).st_mtime_ns, before)
        self.assertFalse(os.path.exists(self.idx + ".lock"))

    def test_diff_does_not_touch_index(self):
        # ⚠GIT_OPTIONAL_LOCKS does not cover `git diff`: it gets a copy of the index (git_filters.own_index).
        with open(os.path.join(self.td.name, "b.txt"), "w", encoding="utf-8") as f:
            f.write("b\n")
        subprocess.run(["git", "-C", self.td.name, "add", "-N", "b.txt"], check=True, capture_output=True)
        os.utime(os.path.join(self.td.name, "a.txt"), (1, 1))
        before = os.stat(self.idx)
        r = gi._git_run(self.td.name, ["diff", "HEAD", "--raw", "--numstat", "-z", "-M", "--"], 10)
        after = os.stat(self.idx)
        self.assertEqual((r.returncode, after.st_mtime_ns, after.st_ino), (0, before.st_mtime_ns, before.st_ino))
        self.assertEqual([(x["path"], x["st"], x["add"]) for x in rail._raw_numstat(r.stdout)], [("b.txt", "A", 1)])
        text, n = gi._git_run_capped(self.td.name, ["diff", "HEAD"], 10, 9999)
        self.assertEqual((os.stat(self.idx).st_ino, "a.txt" in text, n > 0), (before.st_ino, False, True))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFOs are POSIX only")
    def test_index_that_is_not_a_plain_file(self):
        real = self.idx + ".real"
        os.rename(self.idx, real)
        with tempfile.TemporaryDirectory() as td:
            dst = os.path.join(td, "index")
            os.symlink("/dev/zero", self.idx)
            self.assertFalse(gi.git_filters._copy_index(self.idx, dst))
            os.remove(self.idx)
            os.mkfifo(self.idx)
            self.assertFalse(gi.git_filters._copy_index(self.idx, dst))
            t0 = time.monotonic()
            with self.assertRaises(subprocess.TimeoutExpired):      # git itself waits: its timeout ends it
                gi._git_run(self.td.name, ["diff", "HEAD"], 1)
            self.assertLess(time.monotonic() - t0, 10)
            with unittest.mock.patch.object(gi.git_filters, "INDEX_MAX", 8):
                self.assertFalse(gi.git_filters._copy_index(real, dst))
            self.assertTrue(gi.git_filters._copy_index(real, dst))
            self.assertEqual(os.stat(dst).st_mtime_ns, os.stat(real).st_mtime_ns)
        os.replace(real, self.idx)

    def test_index_of_the_repo_git_uses(self):
        inner = os.path.join(self.td.name, "in")
        g = os.path.join(inner, ".git")
        os.makedirs(g)                       # HEAD and an index but no objects: git goes up to the outer repo
        shutil.copy(os.path.join(self.td.name, ".git", "HEAD"), g)
        with open(os.path.join(g, "index"), "wb") as f:
            f.write(b"x")
        r = gi._git_run(inner, ["diff", "HEAD", "--name-status"], 10)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_touched_binary_is_not_listed(self):
        p = os.path.join(self.td.name, "b.png")
        with open(p, "wb") as f:
            f.write(b"\0\1\2")
        for c in (["add", "b.png"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "y"]):
            subprocess.run(["git", "-C", self.td.name] + c, check=True, capture_output=True)
        os.utime(p, (1, 1))
        ino = os.stat(self.idx).st_ino
        r = gi._git_run(self.td.name, ["diff", "HEAD", "--raw", "--numstat", "-z", "-M", "--"], 10)
        self.assertEqual((r.returncode, r.stdout, os.stat(self.idx).st_ino), (0, "", ino))

    def test_same_size_edit_as_new_as_the_index_is_seen(self):
        # Git compares contents only for files as new as the index: the copy must keep the index time.
        p = os.path.join(self.td.name, "a.txt")
        t = os.stat(self.idx).st_mtime_ns
        os.utime(p, ns=(t, t))
        subprocess.run(["git", "-C", self.td.name, "update-index", "--refresh"], check=True, capture_output=True)
        os.utime(self.idx, ns=(t, t))
        with open(p, "r+", encoding="utf-8") as f:   # same inode, size and time; only the content differs
            f.write("b")
        os.utime(p, ns=(t, t))
        r = gi._git_run(self.td.name, ["-c", "core.trustctime=false", "diff", "--name-only"], 10)
        self.assertEqual((r.returncode, r.stdout), (0, "a.txt\n"))


class StructErrorsNotCached(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self._saved = (ss._struct_disk_read, ss._struct_disk_write, ss._struct_build, dict(ss._struct_blob_cache))
        ss._struct_disk_read = lambda *a, **k: None
        ss._struct_disk_write = lambda *a, **k: None

    def tearDown(self):
        ss._struct_disk_read, ss._struct_disk_write, ss._struct_build = self._saved[:3]
        ss._struct_blob_cache.clear(); ss._struct_blob_cache.update(self._saved[3])
        self.td.cleanup()

    def _keys(self, kind, path):
        return [k for k in ss._struct_blob_cache if k[0] == kind and k[1] == path]

    def test_bad_tar_not_cached(self):
        p = os.path.join(self.td.name, "b.tar.gz")
        with open(p, "wb") as f:
            f.write(b"not a gzip")
        self.assertIsNone(ss._struct_tar(p))
        self.assertEqual(self._keys("tar", p), [])

    def test_plain_error_not_cached_but_size_cap_is(self):
        p = os.path.join(self.td.name, "x.py")
        with open(p, "w", encoding="utf-8") as f:
            f.write("x = 1\n")

        def boom(*a, **k):
            raise RuntimeError("parse")
        ss._struct_build = boom
        self.assertIsNone(ss._struct_plain(p, "x.py"))
        self.assertEqual(self._keys("bak", p), [])
        saved_max = ss.STRUCT_MAX_BYTES
        ss.STRUCT_MAX_BYTES = 1
        try:
            self.assertIsNone(ss._struct_plain(p, "x.py"))
        finally:
            ss.STRUCT_MAX_BYTES = saved_max
        self.assertEqual(len(self._keys("bak", p)), 1)


if __name__ == "__main__":
    unittest.main()
