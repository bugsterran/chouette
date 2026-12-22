"""Session row project = git root of the cwd (a shell cd into a repo subfolder is the same project). Temp dirs only."""
import os
import shutil
import tempfile
import unittest

from tests._load import chouette

from unittest import mock

from tests import test_history_units as HU

sessions = chouette("sessions")
gitinfo = chouette("gitinfo")
ident = chouette("ident")
H = HU.H


class ProjRoot(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        old = dict(ident._PROJ_ROOT)
        ident._PROJ_ROOT.clear()
        self.addCleanup(lambda: (ident._PROJ_ROOT.clear(), ident._PROJ_ROOT.update(old)))
        old_miss = dict(ident._PROJ_MISS)
        ident._PROJ_MISS.clear()
        self.addCleanup(lambda: (ident._PROJ_MISS.clear(), ident._PROJ_MISS.update(old_miss)))
        self.now = [1000.0]
        p = mock.patch.object(ident, "_mono", lambda: self.now[0])
        p.start()
        self.addCleanup(p.stop)

    def mk(self, *parts):
        p = os.path.join(self.tmp, *parts)
        os.makedirs(p, exist_ok=True)
        return p

    def proj(self, cwd):
        r = sessions._proj_root(cwd)
        return sessions._proj_name(r), r

    def test_subfolder_is_repo_root(self):
        root = self.mk("repo-a")
        self.mk("repo-a", ".git")
        deep = self.mk("repo-a", "backup", "x", "y")
        self.assertEqual(self.proj(deep), ("repo-a", root))
        self.assertEqual(self.proj(root), ("repo-a", root))

    def test_worktree_git_file(self):
        wt = self.mk("repo-b", ".claude", "worktrees", "agent-1")
        with open(os.path.join(wt, ".git"), "w", encoding="utf-8") as f:
            f.write("gitdir: /nowhere\n")
        self.assertEqual(self.proj(self.mk("repo-b", ".claude", "worktrees", "agent-1", "sub")), ("repo-b", wt))

    def test_git_root_at_home_ignored(self):
        self.mk(".git")
        d = self.mk("dot", "proj")
        with mock.patch.object(ident, "_real_home", lambda: self.tmp):
            self.assertEqual(self.proj(d), ("proj", d))

    def test_windows_name_is_basename(self):
        import ntpath
        import types
        with mock.patch.object(ident, "os", types.SimpleNamespace(path=ntpath, sep="\\")), \
                mock.patch.object(ident, "proj_aliases", lambda: {"C:/w/repo-b": "Nice"}), \
                mock.patch.object(ident, "_proj_root", lambda c: c):
            self.assertEqual(ident._proj_name("C:\\w\\repo-a"), "repo-a")
            self.assertEqual(ident._proj_name("C:\\w\\repo-b"), "Nice")
            self.assertEqual(ident._proj_name("C:\\w\\proj-C\\admin\\.claude\\worktrees\\agent-x"), "proj-C/admin")

    def test_git_init_after_miss_is_seen_after_ttl(self):
        d = self.mk("late", "sub")
        self.assertEqual(self.proj(d), ("sub", d))
        self.mk("late", ".git")
        self.assertEqual(self.proj(d), ("sub", d))          # miss still cached inside the TTL (no walk per row)
        self.now[0] += ident.PROJ_MISS_TTL
        root = os.path.join(self.tmp, "late")
        self.assertEqual(self.proj(d), ("late", root))       # was stuck on "sub" until restart
        self.assertEqual(ident._PROJ_ROOT.get(d), root)       # a hit is kept without TTL

    def test_outside_git_unchanged(self):
        d = self.mk("plain", "backup")
        self.assertEqual(self.proj(d), ("backup", d))
        self.assertEqual(sessions._proj_root(""), "")
        self.assertEqual(sessions._proj_root(None), "")



class HistorySubdir(unittest.TestCase):
    """History: a session whose cwd is a repo subfolder is listed under the repo."""
    setUp, tearDown = HU.HistoryUnitsTest.setUp, HU.HistoryUnitsTest.tearDown

    def test_units_project_is_repo(self):
        repo = os.path.join(self.root, "repo-h")
        sub = os.path.join(repo, "backup")
        os.makedirs(os.path.join(repo, ".git"))
        os.makedirs(sub)
        ident._PROJ_ROOT.clear()
        H._hist_cwd.clear()
        with mock.patch.object(H, "_cwd_from_slug", lambda s: sub):
            out = H.history_units(HU.SID)
        self.assertEqual((out["cwd"], out["project"]), (sub, "repo-h"))


class ProjAlias(unittest.TestCase):
    """The mailbox id saved for a project path names it on screen; no entry = the folder name."""
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for m in (ident, chouette("bus")):
            p = mock.patch.object(m, "DATA_DIR", self.tmp)
            p.start()
            self.addCleanup(p.stop)
        ident._ALIASES.clear()
        self.addCleanup(ident._ALIASES.clear)
        p = mock.patch.object(ident, "_proj_root", lambda c: c)
        p.start()
        self.addCleanup(p.stop)

    def save(self, d):
        import json
        with open(os.path.join(self.tmp, "identity.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)

    def test_alias_else_folder(self):
        r = os.path.join(self.tmp, "w")
        a, b = os.path.join(r, ".tool-dir"), os.path.join(r, "plain")
        self.assertEqual(ident._proj_name(a), ".tool-dir")                  # no identity.json
        self.save({a: "Nice", os.path.join(r, "admin"): "back-office", "default": "x", "pi:" + b: "plain-pi", "codex:" + b: "plain-codex", b + "2": 7, b + "3": " "})
        self.assertEqual(ident._proj_name(a), "Nice")
        self.assertEqual(ident._proj_name(os.path.join(r, "admin")), "back-office")   # before the generic-folder rule
        self.assertEqual(ident._proj_name(b), "plain")                      # a CLI's own mailbox does not name the project
        self.assertEqual(ident._proj_name(b + "2"), "plain2")
        self.assertEqual(ident._proj_name(b + "3"), "plain3")
        self.assertEqual(ident._proj_name(os.path.join(a, ".claude", "worktrees", "agent-1")), "Nice")
        self.assertEqual([ident.folder_name(a + os.sep), ident.folder_name(b), ident.folder_name(None)], ["Nice", "plain", ""])

    def test_home_path_also_keyed_by_tilde(self):
        a, b = os.path.join(self.tmp, "h", ".tool-dir"), os.path.join(self.tmp, "h2", "x")
        self.save({a: "Nice", b: "other"})
        with mock.patch.object(ident, "_real_home", lambda: os.path.join(self.tmp, "h")):
            self.assertEqual(ident.proj_aliases(), {a.replace(os.sep, "/"): "Nice", "~/.tool-dir": "Nice", b.replace(os.sep, "/"): "other"})

    def test_token_rows_named_without_a_live_session(self):
        bs = chouette("burn_scan")
        with mock.patch.object(bs, "sessions_rows", lambda **k: []), mock.patch.object(bs, "proj_aliases", lambda: {"/w/tool-dir": "Nice"}):
            self.assertEqual(bs._slug_name("-w-tool-dir"), "Nice")
            self.assertEqual(bs._slug_name("-w-other"), "-w-other")

    def test_new_login_is_picked_up_and_broken_file_is_folder(self):
        a = os.path.join(self.tmp, "w", "dir")
        self.save({a: "one"})
        self.assertEqual(ident._proj_name(a), "one")
        self.save({a: "another"})                                           # size changes, so does the stamp
        self.assertEqual(ident._proj_name(a), "another")
        with open(os.path.join(self.tmp, "identity.json"), "w", encoding="utf-8") as f:
            f.write("[]")
        self.assertEqual(ident._proj_name(a), "dir")


if __name__ == "__main__":
    unittest.main()
