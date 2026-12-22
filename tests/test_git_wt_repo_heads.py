"""/api/state `repoHead` (chouette/git_wt.py `repo_heads`): written `crepos` root -> current branch or short commit id.
Fake checkouts in a temp dir (plain files, no git process, no live repos, no clock)."""
import os
import shutil
import tempfile
import unittest

from tests._load import chouette
from tests.test_state_guard import _READERS

g = chouette("git_wt")
st = chouette("state")


def rows(*ps):
    return [{"sid": "a", "crepos": [[p, "w"] for p in ps]}]


class _Tmp(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)

    def put(self, rel, data):
        p = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return p

    def repo(self, name, head):
        self.put(name + "/.git/HEAD", head)
        return os.path.join(self.d, name)


class RepoHeads(_Tmp):
    def test_main_worktree_submodule(self):
        main = self.repo("app", "ref: refs/heads/dev\n")
        gd = os.path.dirname(self.put("app/.git/worktrees/fix/HEAD", "ref: refs/heads/feature/#653\n"))
        self.put("app-wt/.git", "gitdir: " + gd + "\n")
        self.put("app/.git/modules/sub/HEAD", "ref: refs/heads/release/1.2\n")
        self.put("app/sub/.git", "gitdir: ../.git/modules/sub\n")
        wt, sub = os.path.join(self.d, "app-wt"), os.path.join(self.d, "app", "sub")
        self.assertEqual(g.repo_heads(rows(main, wt, sub)), {main: "dev", wt: "feature/#653", sub: "release/1.2"})

    def test_only_written_abs_roots(self):
        r = self.repo("lib", "ref: refs/heads/dev\n")
        calls, old = [], g._head_ref
        self.addCleanup(setattr, g, "_head_ref", old)
        g._head_ref = lambda p: calls.append(p) or old(p)
        bad = [None, "x", {}, {"crepos": None}, {"crepos": "x"},
               {"crepos": [[r + "2", "t"], ["rel/lib", "w"], ["", "w"], [None, "w"], [3, "w"], [r], "ab", None]}]
        self.assertEqual(g.repo_heads(bad + rows(r) + rows(r)), {r: "dev"})
        self.assertEqual(calls, [r])
        for x in (None, "x", {"crepos": [[r, "w"]]}):
            self.assertEqual(g.repo_heads(x), {}, x)

    def test_switch_seen_next_call(self):
        r = self.repo("lib", "ref: refs/heads/dev\n")
        self.assertEqual(g.repo_heads(rows(r)), {r: "dev"})
        self.repo("lib", "ref: refs/heads/feature/x\n")
        self.assertEqual(g.repo_heads(rows(r)), {r: "feature/x"})

    def test_detached_and_unknown(self):
        for n in (40, 64):
            r = self.repo("sha%d" % n, ("0a1b2c3d" * 8)[:n] + "\n")
            self.assertEqual(g.repo_heads(rows(r)), {r: "0a1b2c3"})
        self.assertEqual(g._head_ref(self.repo("max", "ref: refs/heads/" + "x" * (g.HEAD_MAX - 16))), "x" * (g.HEAD_MAX - 16))
        bad = {"reftable": "ref: refs/heads/.invalid\n", "big": "ref: refs/heads/" + "x" * (g.HEAD_MAX - 15), "ctl": "ref: refs/heads/a\x07b",
               "nl": "ref: refs/heads/a\nsecret", "bidi": "ref: refs/heads/a\u202eb", "utf8": b"ref: refs/heads/\xff\xfe",
               "other": "ref: refs/remotes/origin/dev", "short": "0a1b2c3", "sha41": "a" * 41, "text": "PASSWORD", "empty": ""}
        ps = [self.repo(k, v) for k, v in bad.items()]
        ps += [os.path.join(self.d, "gone"), self.d + "/nul\0"]
        self.put("nogitdir/.git", "hello")
        os.makedirs(os.path.join(self.d, "dirhead", ".git", "HEAD"))
        ps += [os.path.join(self.d, x) for x in ("nogitdir", "dirhead")]
        if hasattr(os, "mkfifo"):
            os.makedirs(os.path.join(self.d, "fifo", ".git"))
            os.mkfifo(os.path.join(self.d, "fifo", ".git", "HEAD"))
            ps.append(os.path.join(self.d, "fifo"))
        try:
            os.makedirs(os.path.join(self.d, "link", ".git"))
            os.symlink(self.put("target", "ref: refs/heads/dev"), os.path.join(self.d, "link", ".git", "HEAD"))
            ps.append(os.path.join(self.d, "link"))
        except OSError:
            pass                           # Windows without the symlink right
        for p in ps:
            self.assertEqual(g.repo_heads(rows(p)), {}, p)


class StateWiresRepoHead(_Tmp):
    def setUp(self):
        super().setUp()
        for k, v in _READERS.items():
            self.addCleanup(setattr, st, k, getattr(st, k))
            setattr(st, k, v)

    def test_state_wires_repoHead(self):
        r = self.repo("lib", "ref: refs/heads/dev\n")
        st.sessions_cached = lambda **k: ([{"sid": "a", "cwd": r, "repos": [], "crepos": [[r, "w"]]}], True)
        self.assertEqual(st.state()["repoHead"], {r: "dev"})

        def boom(p):
            raise RuntimeError("x")
        self.addCleanup(setattr, g, "_head_ref", g._head_ref)
        g._head_ref = boom
        self.assertEqual(st.state()["repoHead"], {})


if __name__ == "__main__":
    unittest.main()
