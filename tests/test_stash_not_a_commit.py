"""A stash is not a commit: file history, commit links and the Branches graph leave out `refs/stash`. Real git, temp repo."""
import os
import tempfile
import time
import unittest
from unittest import mock

from tests._fs import rmtree_force
from tests._load import chouette
from tests.test_git_write import ENV, put, sh


class Stash(unittest.TestCase):
    def test_stash_left_out_other_refs_kept(self):
        p = mock.patch.dict(os.environ, ENV)
        p.start()
        self.addCleanup(p.stop)
        r = os.path.realpath(tempfile.mkdtemp(prefix="chouette-stash-"))
        self.addCleanup(rmtree_force, r)
        sh(r, "init", "-q", "-b", "main")
        f = os.path.join(r, "a.txt")
        put(f, "one\n")
        sh(r, "add", "a.txt")
        sh(r, "commit", "-q", "-m", "c1")
        sh(r, "switch", "-q", "-c", "side")
        put(f, "two\n")
        sh(r, "commit", "-q", "-am", "c2")
        sh(r, "tag", "kept")
        sh(r, "switch", "-q", "main")
        sh(r, "branch", "-D", "side")                                 # c2 is held by the tag alone
        put(f, "three\n")
        put(os.path.join(r, "new.txt"), "x\n")
        sh(r, "stash", "push", "-q", "-u")
        self.assertIn("WIP on main", sh(r, "log", "--all", "--format=%s"))
        now = time.time()                                             # ⚠not since 0: git reads `@0` as «now»
        got = {"history": [c["s"] for c in chouette("file_hist")._commits(r, "a.txt", now - 3600, now)],
               "links": [c[2] for c in chouette("commit_link")._cl_log(r)]}
        g = chouette("git").branch_graph(r, 10, _warm=True)
        self.assertTrue(g["ok"], g)
        self.assertEqual(len(g["commits"]), 2, g["commits"])
        for k, subjects in got.items():
            self.assertEqual(sorted(subjects), ["c1", "c2"], k)


if __name__ == "__main__":
    unittest.main()
