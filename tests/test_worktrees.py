"""`_worktrees`: prunable (dead) worktrees are not work units; the main entry is a real work folder, never a git dir.
Real git only on throwaway repos in a temp dir."""
import os
import subprocess
import tempfile
import types
import unittest
from unittest import mock

from tests._fs import rmtree_force
from tests._load import chouette
from tests.test_git_write import ENV, put, rename_case, separate, sh, submodule

gi = chouette("git_wtlist")
git_run = chouette("gitinfo")._git_run

PORCELAIN = """worktree /repo/main
HEAD ecf954a4aaaaaaaa
branch refs/heads/main

worktree /tmp/gone/bl-fold
HEAD 3b2f23a4bbbbbbbb
detached
prunable gitdir file points to non-existent location

worktree /repo/wt-live
HEAD 1234567ccccccccc
branch refs/heads/fix/x

"""


def _run(args):
    return types.SimpleNamespace(returncode=0, stdout=PORCELAIN)


class Worktrees(unittest.TestCase):
    def test_prunable_dropped(self):
        ws, held = gi._worktrees(_run, "/repo/main")
        self.assertIsNone(held)
        self.assertEqual([w["branch"] for w in ws], ["main", "fix/x"])
        self.assertTrue(ws[0]["main"])
        self.assertFalse(ws[1]["main"])


class RealFolder(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, ENV)
        p.start()
        self.addCleanup(p.stop)
        t = self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-wl-"))
        self.addCleanup(rmtree_force, t)
        r = self.repo = os.path.join(t, "r")
        os.makedirs(r)
        sh(r, "init", "-q", "-b", "main")
        put(os.path.join(r, "a.txt"), "one\n")
        sh(r, "add", "a.txt")
        sh(r, "commit", "-q", "-m", "c1")
        self.calls = []

    def wts(self, cwd, config=None, arg="core.worktree"):
        """(wts, held) from `cwd`; `config` replaces the git answer to the call with `arg` (an exception is raised)."""
        def run(args):
            self.calls.append(args)
            if config is not None and arg in args:
                if isinstance(config, Exception):
                    raise config
                return config
            return git_run(cwd, args, 10)
        del self.calls[:]
        return gi._worktrees(run, cwd)

    def linked(self, f, name):
        d = os.path.join(self.tmp, name)
        sh(f, "worktree", "add", "-q", "-b", name, d)
        return d

    def test_R2_main_is_real_folder(self):
        s, sgd = submodule(self.repo, self.repo)
        f, fgd = separate(self.tmp)
        swt, fwt = self.linked(s, "sub-wt"), self.linked(f, "sep-wt")
        for cwd, main, wt in ((s, s, swt), (os.path.join(s, "pkg"), s, swt), (swt, s, swt), (f, f, fwt),
                              (os.path.join(f, "pkg"), f, fwt)):
            with self.subTest(cwd=cwd):
                ws, held = self.wts(cwd)
                self.assertIsNone(held)
                self.assertEqual([(w["path"], w["main"]) for w in ws], [(main, True), (wt, False)])
                self.assertEqual(ws[0]["branch"], "main")
                self.assertFalse({sgd, fgd} & {w["path"] for w in ws})

    def test_R2_path_is_the_on_disk_spelling(self):
        for f in (submodule(self.repo, self.repo)[0], separate(self.tmp)[0]):
            disk = rename_case(self, f)                          # a submodule's core.worktree keeps the old name
            self.assertIn(os.path.basename(disk), os.listdir(os.path.dirname(disk)))
            for cwd in (disk, f):
                with self.subTest(cwd=cwd):
                    ws, held = self.wts(cwd)
                    self.assertEqual(([w["path"] for w in ws], held), ([disk], None))

    def test_linked_folder_renamed_in_case_only(self):
        wt = self.linked(self.repo, "wt")
        disk = rename_case(self, wt)                             # git's own record keeps the old spelling
        for cwd in (self.repo, disk):
            with self.subTest(cwd=cwd):
                self.assertEqual([w["path"] for w in self.wts(cwd)[0]], [self.repo, disk])

    def test_disk_name_of_a_missing_folder_is_unchanged(self):
        ident, gone = chouette("ident"), os.path.join(self.tmp, "gone")
        self.assertEqual(ident._disk_name(gone), gone)
        with mock.patch.object(ident, "F_GETPATH", None):
            self.assertEqual(ident._disk_name(self.repo), self.repo)

    def test_session_root_has_the_same_spelling(self):
        wt, wt_of = self.linked(self.repo, "wt"), chouette("gitinfo")._wt_of
        disk = rename_case(self, wt)
        for cwd in (disk, wt):
            with self.subTest(cwd=cwd):
                self.assertEqual(wt_of(cwd), {"root": disk, "main": self.repo, "name": os.path.basename(disk)})

    def test_R2_toplevel_not_confirmed_is_unknown(self):
        f, _gd = separate(self.tmp)
        ans = types.SimpleNamespace
        for bad in (subprocess.TimeoutExpired("git", 6), ans(returncode=128, stdout=""), ans(returncode=0, stdout=""),
                    ans(returncode=0, stdout=self.repo + "\n")):
            with self.subTest(bad=bad):
                self.assertEqual(self.wts(f, bad, "--show-toplevel"), ([], "main"))

    def test_R2_unknown_main_left_out(self):
        f, _gd = separate(self.tmp)
        fwt = self.linked(f, "sep-wt")
        ws, held = self.wts(fwt)
        self.assertEqual(([(w["path"], w["main"]) for w in ws], held), ([(fwt, False)], "main"))
        sh(f, "checkout", "-q", "--detach")
        self.assertEqual(self.wts(fwt)[1], "")                    # detached: still not «main is fine»

    def test_R2_ordinary_repo_one_call(self):
        wt = self.linked(self.repo, "wt")
        for cwd in (self.repo, wt):
            ws, held = self.wts(cwd)
            self.assertEqual(([w["path"] for w in ws], held), ([self.repo, wt], None))
            self.assertEqual(self.calls, [["worktree", "list", "--porcelain"]])

    def test_R2_only_the_first_entry_is_resolved(self):
        # A locked worktree record of a bare repo may name any folder, another repo's git dir included.
        _f, gd = separate(self.tmp)
        bare = os.path.join(self.repo, ".git")
        out = "worktree %s\nbare\n\nworktree %s\nHEAD aaaaaaa\nbranch refs/heads/b\nlocked\n\n" % (bare, gd)
        calls = []

        def run(args):
            calls.append(args)
            return types.SimpleNamespace(returncode=0, stdout=out)
        ws, held = gi._worktrees(run, self.repo)
        self.assertEqual(([w["path"] for w in ws], held, len(calls)), ([gd], None, 1))

    def test_R2_config_timeout_is_unknown(self):
        f, _gd = separate(self.tmp)
        ans = types.SimpleNamespace
        for bad in (subprocess.TimeoutExpired("git", 6), OSError(), ans(returncode=128, stdout=""), ans(returncode=0, stdout="\0"),
                    ans(returncode=0, stdout="//host/share\0"), ans(returncode=0, stdout="\\\\host\\share\0")):
            with self.subTest(bad=bad):
                self.assertEqual(self.wts(f, bad), ([], "main"))  # never the cwd's root


if __name__ == "__main__":
    unittest.main()
