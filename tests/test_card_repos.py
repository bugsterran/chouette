"""Row `crepos` (write_repos.card_repos + gitinfo.session_touched): the Overview card's repos come from file-tool paths and
explicit writes only, never a Bash mention or a script's cwd fallback; every root is a `repos` string. Tmp repos only."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests._load import chouette

wr = chouette("write_repos")
gi = chouette("gitinfo")
memo = chouette("memo")

NOW = 1790000000.0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CardRepos(unittest.TestCase):
    def patch(self, mod, name, val):
        old = getattr(mod, name)
        setattr(mod, name, val)
        self.addCleanup(setattr, mod, name, old)

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="chouette-cr-"))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.ra, self.rb, self.rc = (self.repo(n) for n in ("ra", "rb", "rc"))
        self.patch(gi, "_HOME", os.path.join(self.base, "u"))
        self.patch(gi, "_PATH_RE", gi._path_re(self.base))   # home parent = the tmp base, never the real one
        self.patch(gi, "_GITROOT", {})
        self.patch(gi, "_GITROOT_MISS", gi.BoundedMemo(gi.GITROOT_MAX))
        self.patch(gi, "_REPO_CACHE", {})
        self.patch(gi, "_mono", lambda: 100.0)
        self.patch(wr, "_now", lambda: NOW)
        for n in ("_WR_FILE", "_WR_SUBS", "_WR_OUT", "_WR_RP", "_WR_IGN", "_WR_DIR"):
            self.patch(wr, n, wr.BoundedMemo(64))
        self.patch(wr, "_WR_PENDING", {})
        self.patch(wr._WR_BG, "spawn", memo.run_inline)
        # ⚠a test whose spawn never runs leaves its key in `_on`; later kicks in this process would then skip spawn
        self.patch(wr._WR_BG, "_on", set())
        os.makedirs(os.path.join(self.base, "proj"))
        self.fp = os.path.join(self.base, "proj", "s1.jsonl")

    def repo(self, name):
        r = os.path.join(self.base, "u", name)
        os.makedirs(os.path.join(r, ".git"))
        return r

    def tu(self, name, **inp):
        return json.dumps({"type": "assistant", "cwd": self.ra,
                           "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}})

    def pi(self, name, path):
        return json.dumps({"type": "message", "message": {"role": "assistant", "content": [
            {"type": "toolCall", "id": "c1", "name": name, "arguments": {"path": path}}]}})

    def row(self, lines):
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write("".join(x + "\n" for x in lines))
        os.utime(self.fp, (NOW, NOW))
        repos, w = wr.merge_written(gi.session_repos(self.fp, NOW, self.ra), wr.session_wrepos(self.fp, NOW, self.ra))
        c = wr.card_repos(repos, self.fp, NOW, self.ra)
        if c is not None:
            self.assertTrue({r for r, _k in c} <= set(repos), (c, repos))   # a chip's «Changes» path is allowed
        return repos, w, c

    def test_bash_mention_is_no_card_repo(self):
        repos, _w, c = self.row([self.tu("Bash", command="grep -rn x %s/src; git -C %s log" % (self.rb, self.rc)),
                                 self.tu("Grep", path=self.rb), self.tu("Glob", path=self.rc, pattern="*.py")])
        self.assertIn(self.rb, repos)                     # `repos` keeps the mention (diff allow-list)
        self.assertIn(self.rc, repos)
        self.assertEqual(c, [])

    def test_read_is_touched_edit_is_written(self):
        _r, _w, c = self.row([self.tu("Read", file_path=os.path.join(self.rb, "x.py")),
                              self.tu("Edit", file_path=os.path.join(self.rc, "y.py"), old_string="a", new_string="b")])
        self.assertEqual(sorted(c), [[self.rb, "t"], [self.rc, "w"]])

    def test_notebook_and_multiedit(self):
        _r, _w, c = self.row([self.tu("NotebookEdit", notebook_path=os.path.join(self.rb, "n.ipynb")),
                              self.tu("MultiEdit", file_path=os.path.join(self.rc, "m.py"))])
        self.assertEqual(sorted(c), [[self.rb, "w"], [self.rc, "w"]])

    def test_removed_root_is_absent_but_stays_in_repos(self):
        _r, _w, c = self.row([self.tu("Edit", file_path=os.path.join(self.rb, "x.py")),
                              self.tu("Read", file_path=os.path.join(self.rc, "y.py"))])
        self.assertEqual(sorted(c), [[self.rb, "w"], [self.rc, "t"]])
        shutil.rmtree(self.rb)                            # a subagent worktree removed after its run
        self.patch(wr, "_now", lambda: NOW + 60)          # next 60 s bucket: the directory check is asked again
        repos, w, c = self.row([self.tu("Edit", file_path=os.path.join(self.rb, "x.py")),
                                self.tu("Read", file_path=os.path.join(self.rc, "y.py"))])
        self.assertIn(self.rb, repos)                     # `repos`/`wrepos` unchanged
        self.assertIn(self.rb, w)
        self.assertEqual(c, [[self.rc, "t"]])

    @unittest.skipIf(os.name == "nt", "POSIX shell text: a C:\\ path in a Bash command string is read as backslash escapes")
    def test_implicit_script_write_after_cd_is_not_written(self):
        _r, w, c = self.row([self.tu("Bash", command="cd %s && python3 -c \"f=open(name,'w')\"" % self.rb)])
        self.assertIn(self.rb, w)                         # `wrepos` keeps the cwd fallback
        self.assertEqual(c, [])

    @unittest.skipIf(os.name == "nt", "POSIX shell text: a C:\\ path in a Bash command string is read as backslash escapes")
    def test_implicit_write_does_not_upgrade_a_read(self):
        _r, _w, c = self.row([self.tu("Read", file_path=os.path.join(self.rb, "x.py")),
                              self.tu("Bash", command="cd %s && python3 -c \"f=open(name,'w')\"" % self.rb)])
        self.assertEqual(c, [[self.rb, "t"]])

    @unittest.skipIf(os.name == "nt", "POSIX shell text: a C:\\ path in a Bash command string is read as backslash escapes")
    def test_git_c_commit_in_other_repo_is_written(self):
        _r, w, c = self.row([self.tu("Bash", command="git -C %s commit -m x" % self.rb)])
        self.assertIn(self.rb, w)
        self.assertEqual(c, [[self.rb, "w"]])

    @unittest.skipIf(os.name == "nt", "POSIX shell text: a C:\\ path in a Bash command string is read as backslash escapes")
    def test_cd_then_git_write_in_other_repo_is_written(self):
        _r, _w, c = self.row([self.tu("Read", file_path=os.path.join(self.rc, "y.py")),
                              self.tu("Bash", command="cd %s && git merge dev" % self.rc),
                              # a cwd fallback in the same command never masks the git write
                              self.tu("Bash", command="cd %s && python3 -c \"f=open(name,'w')\" && git commit -m x"
                                      % self.rb)])
        self.assertEqual(sorted(c), [[self.rb, "w"], [self.rc, "w"]])

    @unittest.skipIf(os.name == "nt", "POSIX shell text: a C:\\ path in a Bash command string is read as backslash escapes")
    def test_literal_less_script_in_cwd_stays_implicit(self):
        _r, w, c = self.row([self.tu("Bash", command="python3 -c \"f=open(name,'w')\"")])
        self.assertIn(self.ra, w)                         # cwd fallback still feeds `wrepos`
        self.assertEqual(c, [])

    @unittest.skipIf(os.name == "nt", "POSIX shell text: a C:\\ path in a Bash command string is read as backslash escapes")
    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_git_ignored_explicit_write_is_not_written(self):
        ri = os.path.join(self.base, "u", "ri")
        os.makedirs(os.path.join(ri, "arch"))
        subprocess.run(["git", "init", "-q", ri], check=True, capture_output=True)   # local only
        with open(os.path.join(ri, ".gitignore"), "w", encoding="utf-8") as f:
            f.write("arch/\n")
        _r, _w, c = self.row([self.tu("Write", file_path=os.path.join(ri, "arch", "n.json"), content="{}"),
                              self.tu("Bash", command="echo x > %s/arch/o.json" % ri)])
        self.assertEqual(c, [[ri, "t"]])

    def test_subset_of_repos_past_the_cap(self):
        rs = [self.repo("r%d" % i) for i in range(12)]
        repos, _w, c = self.row([self.tu("Read", file_path=os.path.join(r, "f")) for r in rs])
        self.assertEqual(len(c), len(repos) - 1)           # every repo but the cwd's own (never read here)
        self.assertEqual([k for _r, k in c], ["t"] * len(c))

    def test_pi_edit_counts_pi_read_does_not(self):
        _r, _w, c = self.row([self.pi("edit", os.path.join(self.rb, "x.py")), self.pi("read", os.path.join(self.rc, "y.py"))])
        self.assertEqual(c, [[self.rb, "w"]])

    def test_row_wrepos_carries_crepos_for_pi(self):
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write(self.pi("write", os.path.join(self.rb, "x.py")) + "\n")
        repos = gi.session_repos(self.fp, os.path.getmtime(self.fp), self.ra)
        self.assertEqual(wr.row_wrepos(repos, self.fp, self.ra)["crepos"], [[self.rb, "w"]])

    def test_unknown_write_scan_is_absent(self):
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write(self.tu("Edit", file_path=os.path.join(self.rb, "x.py")) + "\n")
        os.utime(self.fp, (NOW, NOW))
        self.patch(wr._WR_BG, "spawn", lambda fn: None)   # background scan never runs
        self.patch(wr, "WR_INLINE_MAX", 10)
        self.assertIsNone(wr.card_repos([self.ra, self.rb], self.fp, NOW, self.ra))   # unknown, never []

    def test_sessions_row_has_crepos(self):
        with open(os.path.join(ROOT, "chouette", "sessions.py"), encoding="utf-8") as f:
            s = f.read()
        self.assertIn('"crepos": _cr', s)
        self.assertIn("card_repos(_rw[0], fp, mt", s)


if __name__ == "__main__":
    unittest.main()
