"""R1: branch_graph marks `merged` per branch (chouette/git.py `_br_merged`) and `branch_cache_drop` forgets a repo.
No live git: `_git_run` and the extras are faked on chouette.git."""
import os
import shutil
import subprocess
import tempfile
import unittest

from tests._load import chouette

g = chouette("git")
SEP = g._BR_SEP


def _ref(full, sha, head=""):
    return SEP.join([full, sha, "", "", "1700000000", head])


class BranchMerged(unittest.TestCase):
    def setUp(self):
        names = ("_git_run", "wt_signals", "remote_info", "wt_order", "_br_seen_note", "_br_warm_start", "_worktrees")
        self._saved = {k: getattr(g, k) for k in names}
        self._cache = dict(g._branch_cache)
        g._branch_cache.clear()
        g.wt_signals = lambda *a, **kw: {"wtSig": {}, "wtTok": {}}
        g.remote_info = lambda cwd: []
        g.wt_order = lambda *a, **kw: []
        g._br_seen_note = lambda *a, **kw: True
        g._br_warm_start = lambda: None
        g._worktrees = lambda run, cwd: ([], None)
        self.calls = []
        self.refs = [_ref("refs/heads/main", "aaaaaaa", "*"), _ref("refs/heads/done", "bbbbbbb"),
                     _ref("refs/heads/wip", "ccccccc"), _ref("refs/remotes/origin/main", "aaaaaaa")]
        self.merged = "refs/heads/main\nrefs/heads/done\nrefs/remotes/origin/main\n"
        self.merged_err = None
        g._git_run = self.fake

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(g, k, v)
        g._branch_cache.clear()
        g._branch_cache.update(self._cache)

    def fake(self, cwd, args, timeout, wait=None):
        self.calls.append(list(args))
        if args[0] == "for-each-ref" and any(a.startswith("--merged") for a in args):
            if self.merged_err:
                raise self.merged_err
            return subprocess.CompletedProcess(args, 0, self.merged, "")
        if args[0] == "for-each-ref":
            return subprocess.CompletedProcess(args, 0, "\n".join(self.refs) + "\n", "")
        if args[0] == "symbolic-ref":
            return subprocess.CompletedProcess(args, 0, "main\n", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    def _by(self, out):
        return {b["name"]: b for b in out["branches"]}

    def test_R1_merged_marks(self):
        out = g.branch_graph("/repo/m", 10)
        by = self._by(out)
        self.assertIs(by["done"]["merged"], True)
        self.assertIs(by["wip"]["merged"], False)
        self.assertIs(by["main"]["merged"], False)            # HEAD's own branch is never marked
        self.assertIs(by["origin/main"]["merged"], True)
        self.assertIn(["for-each-ref", "--merged=HEAD", "--format=%(refname)", "refs/heads", "refs/remotes"], self.calls)
        self.assertIn(("/repo/m", 10), g._branch_cache)

    def test_R1_detached_no_marks(self):
        self.refs = [_ref("refs/heads/main", "aaaaaaa"), _ref("refs/heads/done", "bbbbbbb")]
        g._git_run = lambda cwd, args, timeout, wait=None: (
            subprocess.CompletedProcess(args, 1, "", "") if args[0] == "symbolic-ref" else self.fake(cwd, args, timeout))
        out = g.branch_graph("/repo/d", 10)
        self.assertTrue(out["detached"])
        self.assertTrue(all("merged" not in b for b in out["branches"]))
        self.assertFalse(any(a[0] == "for-each-ref" and "--merged=HEAD" in a for a in self.calls))

    def test_R1_unborn_no_marks(self):
        self.refs = []
        out = g.branch_graph("/repo/u", 10)
        self.assertTrue(out["unborn"])
        self.assertFalse(any("--merged=HEAD" in a for a in self.calls))

    def test_R1_merged_timeout_unknown_not_cached(self):
        self.merged_err = subprocess.TimeoutExpired("git", 6)
        out = g.branch_graph("/repo/t", 10)
        self.assertTrue(out["ok"])
        self.assertTrue(all(b["merged"] is None for b in out["branches"]))   # unknown, never False
        self.assertNotIn(("/repo/t", 10), g._branch_cache)

    def test_R1_merged_error_unknown(self):
        self.merged = None
        g._git_run = lambda cwd, args, timeout, wait=None: (
            subprocess.CompletedProcess(args, 128, "", "") if "--merged=HEAD" in args else self.fake(cwd, args, timeout))
        out = g.branch_graph("/repo/e", 10)
        self.assertTrue(all(b["merged"] is None for b in out["branches"]))

    def test_R2_config_timeout_not_cached(self):
        # Real `_worktrees`: the config read that would name the main work folder times out.
        g._worktrees = self._saved["_worktrees"]
        gd = os.path.realpath(tempfile.mkdtemp(prefix="chouette-gd-"))
        self.addCleanup(shutil.rmtree, gd, True)
        for n in ("objects", "refs"):
            os.mkdir(os.path.join(gd, n))
        open(os.path.join(gd, "HEAD"), "wb").close()
        bases = []
        g.wt_signals = lambda *a, **kw: bases.append(kw.get("base")) or {"wtSig": {}, "wtTok": {}}
        slow = [True]

        def run(cwd, args, timeout, wait=None):
            if args[:2] == ["worktree", "list"]:
                return subprocess.CompletedProcess(args, 0, "worktree %s\nHEAD aaaaaaa\nbranch refs/heads/main\n\n" % gd, "")
            if "core.worktree" in args:
                if slow[0]:
                    raise subprocess.TimeoutExpired("git", 6)
                return subprocess.CompletedProcess(args, 1, "", "")
            return self.fake(cwd, args, timeout)
        g._git_run = run
        out = g.branch_graph("/repo/h", 10)
        self.assertEqual((out["worktrees"], out["wtHeld"]), ([], "main"))
        self.assertNotIn(("/repo/h", 10), g._branch_cache)
        slow[0] = False
        out = g.branch_graph("/repo/h", 10)              # unset: main is still unknown from here, but that is an answer
        self.assertEqual(out["wtHeld"], "main")
        self.assertIn(("/repo/h", 10), g._branch_cache)
        self.assertEqual(bases, ["main", "main"])
        g._worktrees = lambda run, cwd: ([], None)
        self.assertNotIn("wtHeld", g.branch_graph("/repo/i", 10))

    def test_R1_cache_drop(self):
        g._branch_cache[("/repo/a", 80)] = (0, {})
        g._branch_cache[("/repo/a", 120)] = (0, {})
        g._branch_cache[("/repo/b", 80)] = (0, {})
        g.branch_cache_drop("/repo/a")
        self.assertEqual(list(g._branch_cache), [("/repo/b", 80)])
        g._branch_cache[(os.getcwd(), 80)] = (0, {})
        g.branch_cache_drop("")                          # unknown main: not the server's own folder
        self.assertIn((os.getcwd(), 80), g._branch_cache)


if __name__ == "__main__":
    unittest.main()
