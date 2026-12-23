"""Viewer git spawns neutralise repo-local code-running config, and diff bodies are read with a memory cap.
Fakes replace subprocess.run/Popen; FilterDriver and RepoPrograms run real git in temp repos."""
import io
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import unittest.mock

from tests._fs import remove_force
from tests._load import chouette

gi = chouette("gitinfo")


class SafeArgv(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self._run = gi.subprocess.run

        def fake(cmd, **kw):
            self.seen.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        gi.subprocess.run = fake

    def tearDown(self):
        gi.subprocess.run = self._run

    def test_config_overrides_before_subcommand(self):
        gi._git_run("/r", ["status", "--porcelain"], 1)
        cmd = self.seen[0]
        n = len(gi.GIT_SAFE_OPTS)
        self.assertEqual(cmd[:5], ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"])
        self.assertEqual(cmd[1:n + 1], gi.GIT_SAFE_OPTS)
        self.assertEqual(cmd[n + 1:], ["-C", "/r", "status", "--ignore-submodules=dirty", "--porcelain"])

    def test_diff_show_log_get_no_ext_diff_no_textconv(self):
        for sub in ("diff", "show", "log"):
            gi._git_run("/r", [sub, "HEAD"], 1)
            cmd = self.seen[-1]
            i = cmd.index(sub)
            more = ["--ignore-submodules=dirty"] if sub == "diff" else []
            self.assertEqual(cmd[i:], [sub, "--no-ext-diff", "--no-textconv"] + more + ["HEAD"])
        gi._git_run("/r", ["-c", "a.b=", "blame", "--", "diff"], 1)      # global options come before the subcommand
        self.assertEqual(self.seen[-1][-6:], ["-c", "a.b=", "blame", "--no-textconv", "--", "diff"])

    def test_other_subcommands_untouched(self):
        gi._git_run("/r", ["ls-files", "--", ":(literal)log"], 1)
        self.assertNotIn("--no-ext-diff", self.seen[0])


class FakeProc:
    def __init__(self, cmd, data):
        self.args = cmd
        self.stdout = io.StringIO(data)
        self.reads = 0
        self.killed = False
        real = self.stdout.read

        def read(n=-1):
            self.reads += 1
            return real(n)
        self.stdout.read = read

    def kill(self):
        self.killed = True

    def wait(self):
        return 0


class Capped(unittest.TestCase):
    def setUp(self):
        self._popen, self._cnt, self._sem = gi.subprocess.Popen, gi.GIT_COUNT_MAX, gi._GIT_SEM
        gi._GIT_SEM = threading.BoundedSemaphore(gi.GIT_MAX_PROCS)
        self.procs = []

    def tearDown(self):
        gi.subprocess.Popen, gi.GIT_COUNT_MAX, gi._GIT_SEM = self._popen, self._cnt, self._sem

    def _fake(self, data):
        def popen(cmd, **kw):
            p = FakeProc(cmd, data)
            self.procs.append(p)
            return p
        gi.subprocess.Popen = popen

    def test_small_output_whole(self):
        self._fake("abc\n")
        self.assertEqual(gi._git_run_capped("/r", ["show"], 1, 100), ("abc\n", 4))
        self.assertIn("--no-textconv", self.procs[0].args)

    def test_cut_keeps_prefix_and_total(self):
        self._fake("x" * 300_000)
        text, total = gi._git_run_capped("/r", ["show"], 1, 1000)
        self.assertEqual((len(text), total), (1001, 300_000))

    def test_stops_early_past_count_max(self):
        gi.GIT_COUNT_MAX = 200_000
        self._fake("x" * 10_000_000)
        text, total = gi._git_run_capped("/r", ["show"], 1, 1000)
        p = self.procs[0]
        self.assertTrue(p.killed)
        self.assertLess(p.reads, 10)                 # 64K chunks: stopped long before 10M
        self.assertLessEqual(len(text), 1001)
        self.assertLess(total, 10_000_000)


class StructureSpawns(unittest.TestCase):
    """structure / structure_snap spawn git directly; they must use git_argv too."""
    def setUp(self):
        import tempfile, os
        self.td = tempfile.TemporaryDirectory()
        os.mkdir(os.path.join(self.td.name, ".git"))
        self.seen = []
        self._run = gi.subprocess.run

        def fake(cmd, **kw):
            self.seen.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        gi.subprocess.run = fake

    def tearDown(self):
        gi.subprocess.run = self._run
        self.td.cleanup()

    def test_log_and_show(self):
        chouette("structure_snap")._struct_git(self.td.name)
        chouette("structure")._struct_src_at(self.td.name, "a.py", "git", "abc1234", 0)
        log, show = self.seen[0], self.seen[1]
        n = len(gi.GIT_SAFE_OPTS) + 1
        self.assertEqual(log[1:n], gi.GIT_SAFE_OPTS)
        self.assertEqual(show[1:n], gi.GIT_SAFE_OPTS)
        self.assertEqual(show[show.index("show"):], ["show", "--no-ext-diff", "--no-textconv", "abc1234:a.py"])


class FileDiffCapped(unittest.TestCase):
    def setUp(self):
        self.gv = gv = chouette("git_view")
        self._saved = (gv._git_run, gv._git_run_capped, gv.sessions_rows)
        gv.sessions_rows = lambda **k: [{"cwd": "/r", "repos": []}]
        gv._git_run = lambda cwd, args, timeout, wait=None: subprocess.CompletedProcess(args, 0, "", "")
        self.calls = []

        def capped(cwd, args, timeout, cap, wait=None):
            self.calls.append((args, cap))
            return "x" * (cap + 1), 900_000
        gv._git_run_capped = capped

    def tearDown(self):
        self.gv._git_run, self.gv._git_run_capped, self.gv.sessions_rows = self._saved

    def test_full_expand_uses_cap_and_reports_total(self):
        d = self.gv.git_file_diff("/r", "a.py", scope="work")
        self.assertEqual(self.calls[0][1], self.gv.FULL_MAX)
        self.assertEqual((len(d["diff"]), d["cutBytes"]), (self.gv.FULL_MAX, 900_000))


class AttrSource(unittest.TestCase):
    def test_version_gate(self):
        self.assertEqual(gi._attr_opts("git version 2.39.5 (Apple Git-154)"), [])
        self.assertEqual(gi._attr_opts("git version 2.40.0"), ["--attr-source=" + gi.EMPTY_TREE])
        self.assertEqual(gi._attr_opts("git version 3.1"), ["--attr-source=" + gi.EMPTY_TREE])
        self.assertEqual(gi._attr_opts(""), [])


class FilterDriver(unittest.TestCase):
    """Real git in a temp repo only: a `.gitattributes` filter=evil with a local filter.evil.clean must not run.
    Trade-off: with --attr-source=<empty tree>, LFS/eol attributes are ignored for display too."""
    def setUp(self):
        import os, tempfile
        if not any(a.startswith("--attr-source=") for a in gi.GIT_SAFE_OPTS):
            self.skipTest("git < 2.40: --attr-source unsupported")
        self.td = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.td.name, "r")
        self.marker = os.path.join(self.td.name, "MARKER")
        os.mkdir(self.repo)
        env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        self.env = env

        def git(*a):
            subprocess.run(["git", "-C", self.repo] + list(a), check=True, env=env, capture_output=True)
        git("init", "-q")
        with open(os.path.join(self.repo, "f.txt"), "w", encoding="utf-8") as f:
            f.write("a\n")
        git("add", "f.txt")
        git("commit", "-qm", "init")
        git("config", "filter.evil.clean", "touch '%s'; cat" % self.marker)
        with open(os.path.join(self.repo, ".gitattributes"), "w", encoding="utf-8") as f:
            f.write("* filter=evil\n")
        with open(os.path.join(self.repo, "f.txt"), "a", encoding="utf-8") as f:
            f.write("b\n")
        self._env = gi.git_env
        gi.git_env = lambda: dict(env, GIT_OPTIONAL_LOCKS="0")

    def tearDown(self):
        gi.git_env = self._env
        self.td.cleanup()

    def test_viewer_status_diff_do_not_run_filter(self):
        import os
        st = gi._git_run(self.repo, ["status", "--porcelain"], 10)
        self.assertIn("f.txt", st.stdout)
        text, _ = gi._git_run_capped(self.repo, ["diff"], 10, 100000)
        self.assertIn("+b", text)
        self.assertFalse(os.path.exists(self.marker))

    def test_control_plain_git_runs_filter(self):
        import os
        subprocess.run(["git", "-C", self.repo, "diff"], env=self.env, capture_output=True)
        self.assertTrue(os.path.exists(self.marker))


class RepoPrograms(unittest.TestCase):
    """Real git in a temp repo: no program named by the repo's own config runs from a viewer read. Every case also runs
    plain git (`control`) to show that the fixture does start its program."""

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.marker, self.t = os.path.join(self.d, "MARKER"), 1000
        self.touch = "touch '%s'" % self.marker
        p = unittest.mock.patch.dict(os.environ, {
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
        p.start()
        self.addCleanup(p.stop)
        self.repo = self.mk(os.path.join(self.d, "r"))

    def git(self, repo, *a, **kw):
        return subprocess.run(["git", "-C", repo] + list(a), check=True, capture_output=True, **kw).stdout.decode().strip()

    def mk(self, repo):
        os.makedirs(repo)
        self.git(repo, "init", "-q")
        self.write(repo, "f.txt", "a\n")
        self.git(repo, "add", "f.txt")
        self.git(repo, "commit", "-qm", "i")
        return repo

    def write(self, repo, rel, text, mode="w"):
        with open(os.path.join(repo, *rel.split("/")), mode, encoding="utf-8") as f:
            f.write(text)

    def assign(self, repo, name="evil", key="filter"):
        """info/attributes: --attr-source does not cover it."""
        self.write(repo, ".git/info/attributes", "* %s=%s\n" % (key, name))

    def arm(self, repo, name="evil"):
        self.git(repo, "config", "filter.%s.clean" % name, self.touch + "; cat")
        self.assign(repo, name)

    def age(self):
        """New mtime, same size on every f.txt: git must hash it again (git diff refreshes the index)."""
        self.t += 10
        for d, _dirs, fs in os.walk(self.d):
            if "f.txt" in fs:
                os.utime(os.path.join(d, "f.txt"), (self.t, self.t))

    def ran(self):
        hit = os.path.exists(self.marker)
        if hit:
            os.remove(self.marker)
        return hit

    def safe(self, repo, *cmds):
        """Each viewer read answers (rc 0) without starting the program; plain git starts it for at least one."""
        for c in cmds:
            self.age()
            r = gi._git_run(repo, list(c), 20)
            self.assertEqual(r.returncode, 0, (c, r.stderr))
            self.assertFalse(self.ran(), c)
            self.age()
            gi._git_run_capped(repo, list(c), 20, 10000)
            self.assertFalse(self.ran(), c)
        for c in cmds:
            self.age()
            subprocess.run(["git", "-C", repo] + list(c), capture_output=True, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
        self.assertTrue(self.ran(), "control: the program never runs here")

    READS = (["status", "--porcelain", "-uno"], ["diff", "--numstat"], ["diff", "HEAD"], ["blame", "f.txt"])

    def test_info_attributes_filter(self):
        self.arm(self.repo)
        self.safe(self.repo, *self.READS)

    def test_process_filter_and_required(self):
        self.git(self.repo, "config", "filter.evil.process", self.touch)
        self.git(self.repo, "config", "filter.evil.required", "true")
        self.assign(self.repo)
        self.safe(self.repo, *self.READS)

    def test_odd_filter_names(self):
        for i, (head, name) in enumerate((("[filter.Old]", "old"), ('[FILTER "a=b.c"]', "a=b.c"), ('[filter "q\\"x"]', 'q"x'),
                                          ('[filter.X "y"]', "x.y"), ('[core] [filter "z"]', "z"), ('[filter "\u00e9"]', "\u00e9"))):
            r = self.mk(os.path.join(self.d, "odd%d" % i))
            # ⚠A raw Windows path in a config value (`C:\Users`) is a «bad config line» for git: escape the backslashes.
            self.write(r, ".git/config", '\n%s\n\tclean = "%s; cat"\n' % (head, self.touch.replace("\\", "\\\\")), "a")
            self.assign(r, name)
            self.safe(r, *self.READS[:2])

    def test_included_filter_changes_after_first_read(self):
        self.git(self.repo, "config", "include.path", "x.cfg")
        self.assign(self.repo)
        self.assertEqual(gi._git_run(self.repo, ["status"], 20).returncode, 0)     # the include does not exist yet
        self.git(self.repo, "config", "-f", ".git/x.cfg", "filter.evil.clean", self.touch + "; cat")
        self.safe(self.repo, *self.READS[:2])

    def test_config_change_seen(self):
        self.assign(self.repo)
        self.assertEqual(gi.git_filters.off_opts(self.repo, None, True), [])
        self.arm(self.repo)
        self.safe(self.repo, *self.READS[:2])

    def test_worktree_config_filter(self):
        wt = os.path.join(self.d, "wt")
        self.git(self.repo, "worktree", "add", "-q", wt)
        self.git(self.repo, "config", "extensions.worktreeConfig", "true")
        self.git(wt, "config", "--worktree", "filter.evil.clean", self.touch + "; cat")
        self.assign(self.repo)
        sub = os.path.join(wt, "sub")          # a session cwd is often a subfolder
        os.mkdir(sub)
        self.safe(sub, ["status", "--porcelain"], ["diff"])

    def test_root_as_bare_repo_and_unusable_git_dir(self):
        self.arm(self.repo)
        self.git(self.repo, "config", "core.worktree", self.repo)
        g = os.path.join(self.repo, ".git")
        for n in os.listdir(g):
            shutil.move(os.path.join(g, n), os.path.join(self.repo, n))
        self.safe(self.repo, *self.READS[:2])
        inner = os.path.join(self.repo, "in")
        os.makedirs(os.path.join(inner, ".git"))          # not a repository: git goes up
        self.safe(inner, *self.READS[:2])

    def _submodule(self):
        sub = self.mk(os.path.join(self.repo, "sub"))
        self.git(self.repo, "add", "sub")
        self.git(self.repo, "commit", "-qm", "s")
        return sub

    def test_submodule_filter(self):
        self.arm(self._submodule())
        self.git(self.repo, "config", "submodule.sub.ignore", "none")
        self.safe(self.repo, *self.READS[:3])

    def test_submodule_inline_diff(self):
        sub = self._submodule()
        self.write(sub, "f.txt", "b\n")
        self.git(sub, "commit", "-qam", "2")
        self.git(sub, "config", "diff.external", self.touch)
        self.git(self.repo, "config", "diff.submodule", "diff")
        self.safe(self.repo, ["diff"])
        self.assertIn(" M sub", gi._git_run(self.repo, ["status", "--porcelain"], 20).stdout)     # a moved commit still shows

    def test_diff_drivers(self):
        self.write(self.repo, "f.txt", "b\n")
        self.git(self.repo, "commit", "-qam", "2")
        self.write(self.repo, "f.txt", "c\n")
        for key in ("textconv", "command"):
            self.git(self.repo, "config", "diff.evil." + key, self.touch + "; cat")
            self.assign(self.repo, key="diff")
            self.safe(self.repo, ["diff"], ["show", "HEAD"], ["log", "-p"], ["blame", "f.txt"])

    def test_signature_check(self):
        prog = os.path.join(self.d, "gpg")
        self.write(self.d, "gpg", "#!/bin/sh\n%s\n" % self.touch)
        os.chmod(prog, 0o755)
        raw = self.git(self.repo, "cat-file", "commit", "HEAD").split("\n\n", 1)
        sig = "\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----\n\n"
        sha = self.git(self.repo, "hash-object", "-t", "commit", "-w", "--stdin", input=(raw[0] + sig + raw[1] + "\n").encode())
        self.git(self.repo, "update-ref", "HEAD", sha)
        self.git(self.repo, "config", "log.showSignature", "true")
        self.git(self.repo, "config", "gpg.program", prog)
        self.safe(self.repo, ["log", "-1", "--format=%H"], ["show", "HEAD"])

    def test_partial_clone_fetches_nothing(self):
        cases = ({"core.sshCommand": self.touch + "; false", "remote.origin.url": "ssh://host.invalid/r"},
                 {"remote.origin.url": self.repo, "remote.origin.uploadpack": self.touch + "; false"},
                 {"remote.origin.url": "ext::sh -c " + self.touch.replace(" ", "% "), "protocol.ext.allow": "always"},
                 # handled before the protocol check; a proxy user without a password asks the helper (offline)
                 {"remote.origin.url": "https://127.0.0.1:1/r", "fetch.bundleURI": "https://127.0.0.1:1/b",
                  "http.proxy": "http://u@127.0.0.1:1", "credential.helper": "!" + self.touch + "; :"})
        for i, cfg in enumerate(cases):
            r = self.mk(os.path.join(self.d, "p%d" % i))
            blob = self.git(r, "rev-parse", "HEAD:f.txt")
            for k, v in dict(cfg, **{"core.repositoryformatversion": "1", "extensions.partialClone": "origin",
                                     "remote.origin.promisor": "true"}).items():
                self.git(r, "config", k, v)
            self.write(r, "f.txt", "b\n")
            remove_force(os.path.join(r, ".git", "objects", blob[:2], blob[2:]))
            self.assertIn(" M f.txt", gi._git_run(r, ["status", "--porcelain"], 20).stdout)
            self.assertNotEqual(gi._git_run(r, ["diff"], 20).returncode, 0)
            self.assertFalse(self.ran(), cfg)
            subprocess.run(["git", "-C", r, "diff"], capture_output=True)
            self.assertTrue(self.ran(), cfg)

    def test_each_lazy_fetch_switch(self):
        self.assertEqual(gi.git_env()["GIT_NO_LAZY_FETCH"], "1")          # git 2.45+
        self.assertIn("fetch.parallel=-1", gi.GIT_SAFE_OPTS)              # 2.29+: the child `git fetch` dies on it
        self.assertNotIn("GIT_NO_LAZY_FETCH", gi.git_write_env())
        self.assertNotIn("fetch.parallel=-1", gi.GIT_WRITE_OPTS)
        r = subprocess.run(["git", "-c", "fetch.parallel=-1", "-C", self.repo, "fetch", self.repo], capture_output=True)
        self.assertNotEqual(r.returncode, 0)

    def test_config_hooks(self):
        """`git diff` refreshes the index: git with config hooks then runs post-index-change past core.hooksPath."""
        for i, (name, cfg) in enumerate((("a", ".git/config"), ("a=b.C", ".git/config"), ("inc", "x.cfg"))):
            r = self.mk(os.path.join(self.d, "h%d" % i))
            if cfg == "x.cfg":
                self.git(r, "config", "include.path", "../x.cfg")
            self.write(r, cfg, '[hook "%s"]\n\tcommand = "%s"\n\tevent = post-index-change\n' % (name, self.touch), "a")
            self.age()
            subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", r, "diff"], capture_output=True)
            if not self.ran():
                self.skipTest("this git has no config hooks")
            self.safe(r, ["diff", "HEAD", "--numstat"], ["diff"], ["status", "--porcelain"])

    def test_lfs_like_repo_still_answers(self):
        self.write(self.repo, ".gitattributes", "*.txt filter=lfs\n")
        self.git(self.repo, "add", ".gitattributes")
        self.git(self.repo, "commit", "-qm", "attrs")
        self.git(self.repo, "config", "filter.lfs.clean", "exit 1")
        self.git(self.repo, "config", "filter.lfs.process", "exit 1")
        self.git(self.repo, "config", "filter.lfs.required", "true")
        self.assertEqual(gi._git_run(self.repo, ["status", "--porcelain"], 20).stdout, "")
        self.write(self.repo, "f.txt", "a\nb\n")
        for attrs in ("", "*.txt filter=lfs\n"):
            self.write(self.repo, ".git/info/attributes", attrs)
            self.assertEqual(gi._git_run(self.repo, ["status", "--porcelain"], 20).stdout, " M f.txt\n")
            self.assertEqual(gi._git_run(self.repo, ["diff", "--numstat"], 20).stdout, "1\t0\tf.txt\n")
            self.assertIn("+b\n", gi._git_run_capped(self.repo, ["diff"], 20, 10000)[0])

    def test_no_extra_process_without_include(self):
        self.arm(self.repo)
        seen, run = [], gi.subprocess.run
        with unittest.mock.patch.object(gi.subprocess, "run", lambda c, **k: (seen.append(c), run(c, **k))[1]):
            gi._git_run(self.repo, ["status"], 20)
            self.assertEqual(len(seen), 1)
            self.git(self.repo, "config", "include.path", "x.cfg")
            del seen[:]
            gi._git_run(self.repo, ["status"], 20)
            self.assertEqual(len(seen), 2)

    def test_unlistable_filters_raise(self):
        self.git(self.repo, "config", "filter.a=b.clean", "x")
        with self.assertRaises(OSError):
            gi.git_filters.off_opts(self.repo, None, False)      # git < 2.31 has no --config-env
        self.write(self.repo, ".git/config", "[include]\n\tpath = x.cfg\n")
        with unittest.mock.patch.object(gi.subprocess, "run", lambda c, **k: subprocess.CompletedProcess(c, 128, b"", b"")), \
                self.assertRaises(OSError):
            gi.git_argv(self.repo, ["status"])

    def test_write_keeps_its_transport(self):
        gw = chouette("git_write")
        self.git(self.repo, "remote", "add", "origin", self.mk(os.path.join(self.d, "up")))
        self.assertNotIn("GIT_ALLOW_PROTOCOL", gi.git_write_env())
        rc, text = gw._spawn(gi.git_write_argv(self.repo, ["fetch", "origin"]), 20)
        self.assertEqual(rc, 0, text)
        self.assertFalse([o for o in gi.GIT_WRITE_OPTS if "showSignature" in o or "attr-source" in o])


if __name__ == "__main__":
    unittest.main()
