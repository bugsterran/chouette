"""hooks/ev_hook.py: Bash test/build runs -> evidence rows (tmp DATA_DIR and git fixtures, clock and git patched)."""
import contextlib
import importlib.util
import inspect
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from tests._fs import remove_force, rmtree_force
from tests._load import chouette

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = _load("ev_hook_t", "hooks/ev_hook.py")
rec = _load("evidence_rec_t", "scripts/evidence_rec.py")
SHA = "0123456789abcdef0123456789abcdef01234567"


class _FakeMsvcrt(object):
    LK_UNLCK, LK_NBLCK = 0, 2

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def locking(self, fd, mode, n):
        self.calls.append((mode, n, os.lseek(fd, 0, os.SEEK_CUR)))
        if self.fail and mode == self.LK_NBLCK:
            raise OSError(36, "lock violation")


class WinLock(unittest.TestCase):
    """Windows (simulated: fcntl None + fake msvcrt): rows are appended under a `.lock` sidecar byte-0 lock."""

    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        self.p = os.path.join(d, "sub", "evidence.jsonl")

    def _with(self, m, ms):
        st = contextlib.ExitStack()
        st.enter_context(mock.patch.object(m, "fcntl", None))
        st.enter_context(mock.patch.object(m, "msvcrt", ms))
        st.enter_context(mock.patch.object(m.time, "sleep", lambda s: None))
        return st

    def test_row_written_and_lock_released(self):
        for m in (ev, rec):
            ms = _FakeMsvcrt()
            with self._with(m, ms):
                self.assertTrue(m.append(self.p, '{"a":1}\n'))
            self.assertEqual(ms.calls, [(ms.LK_NBLCK, 1, 0), (ms.LK_UNLCK, 1, 0)], m.__name__)
        with open(self.p, "rb") as f:
            self.assertEqual(f.read(), b'{"a":1}\n{"a":1}\n')
        self.assertTrue(os.path.exists(self.p + ".lock"))

    def test_lock_miss_writes_nothing(self):
        for m in (ev, rec):
            ms = _FakeMsvcrt(fail=True)
            with self._with(m, ms):
                self.assertFalse(m.append(self.p, "{}\n"))
            self.assertEqual(len(ms.calls), m.WIN_LOCK_TRIES)
            self.assertNotIn(ms.LK_UNLCK, [c[0] for c in ms.calls])
        self.assertFalse(os.path.exists(self.p))

    def test_rotation_keeps_lf(self):
        ms = _FakeMsvcrt()
        with self._with(rec, ms):
            for i in range(rec.EV_CAP + 1):
                rec.append(self.p, '{"i":%d}\n' % i)
        with open(self.p, "rb") as f:
            lines = f.read().splitlines(True)
        self.assertEqual(len(lines), rec.EV_KEEP)
        self.assertEqual((lines[-1], b"\r" in b"".join(lines)), (b'{"i":%d}\n' % rec.EV_CAP, False))

    def test_no_lock_at_all_writes_nothing(self):
        for m in (ev, rec):
            with mock.patch.object(m, "fcntl", None), mock.patch.object(m, "msvcrt", None):
                self.assertFalse(m.append(self.p, "{}\n"))
        self.assertFalse(os.path.exists(self.p))


class EvHook(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.data = os.path.join(self.d, "data")
        self.repo = os.path.join(self.d, "repo")
        os.makedirs(os.path.join(self.repo, ".git", "refs", "heads"))
        os.makedirs(os.path.join(self.repo, "sub"))
        with open(os.path.join(self.repo, ".git", "HEAD"), "w", encoding="utf-8") as f:
            f.write("ref: refs/heads/main\n")
        with open(os.path.join(self.repo, ".git", "refs", "heads", "main"), "w", encoding="utf-8") as f:
            f.write(SHA + "\n")
        self.clock = [1000.0]
        self.git = mock.Mock(return_value="")
        for k, v in (("DATA_DIR", self.data), ("EV_FILE", os.path.join(self.data, "evidence.jsonl")),
                     ("START_DIR", os.path.join(self.data, "evstart")), ("NOW", lambda: self.clock[0]),
                     ("git_status", self.git)):
            p = mock.patch.object(ev, k, v)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        shutil.rmtree(self.d)

    def rows(self):
        try:
            with open(ev.EV_FILE, encoding="utf-8") as f:
                return [json.loads(x) for x in f]
        except OSError:
            return []

    def evt(self, name, cmd, tuid="toolu_01", cwd=None, **extra):
        e = {"hook_event_name": name, "tool_name": "Bash", "tool_use_id": tuid, "cwd": cwd or self.repo,
             "tool_input": {"command": cmd, "description": "run"}}
        e.update(extra)
        return ev.handle(e)

    def test_pattern_table(self):
        hits = {"./gradlew test": "test", "gradle build --info": "build", "./gradlew check": "check",
                "mvn test": "test", "CI=1 npm test": "test", 'FOO="a b" ./gradlew test': "test", "mvn verify -q": "check", "npm test": "test", "npm run build": "build",
                "pnpm lint": "lint", "yarn run test": "test", "pytest -q tests": "test",
                "python -m pytest": "test", "python3 -m pytest -x": "test", "go test ./...": "test",
                "cargo test": "test", "cargo build --release": "build", "cd sub && npm test": "test",
                "npm test 2>&1": "test"}
        self.assertIsNone(ev.classify("npm test\nls", self.repo))   # multi-line: rc would be the last line's
        for cmd, kind in hits.items():
            got = ev.classify(cmd, self.repo)
            self.assertEqual(got and got[:2], ("hook-" + kind, kind), cmd)
        skips = ("npm test | tail", "npm test; echo", "npm test || true", "npm test &", "npm test && npm run build",
                 "npm test --watch", "npm test --watchAll", "gradle test --continuous", "gradle test -t",
                 "scripts/check.sh --fast", "cd x && bash scripts/check.sh", "echo npm test", "ls",
                 "git status", "npm install", "cargo run", "go build", "mvn package")
        for cmd in skips:
            self.assertIsNone(ev.classify(cmd, self.repo), cmd)

    def test_ci_classify(self):
        for cmd in ("gh run watch 123 --exit-status", "gh run view 123 --exit-status", "gh run view --exit-status 123",
                    "gh run watch --exit-status 9 -i 5"):
            self.assertEqual(ev.classify(cmd, self.repo), ("ci", None, os.path.realpath(self.repo)), cmd)
        for cmd in ("gh run watch 123", "gh run view 123", "gh run watch 1 --exit-status=1", "gh run watch 1 --exit-status -R o/r",
                    "gh run watch 1 --exit-status --repo o/r", "gh run watch 1 --exit-status --repo=o/r",
                    "gh run watch 1 --exit-status | tail", "gh run watch 1 --exit-status && git push",
                    "gh run watch 1 --exit-status &", "gh run list --exit-status", "echo gh run watch 1 --exit-status",
                    "gh run watch --exit-status", "gh run watch --exit-status -i 5", "gh run watch --exit-status --interval=5",
                    "gh run watch 1 --exit-status\nnpm test"):
            self.assertIsNone(ev.classify(cmd, self.repo), cmd)
        other = os.path.join(self.d, "other")
        os.makedirs(os.path.join(other, ".git", "x"))
        got = ev.classify("cd %s && gh run watch 7 --exit-status" % os.path.join(other, ".git", "x"), self.repo)
        self.assertEqual(got, ("ci", None, os.path.realpath(other)))

    def test_ci_row(self):
        self.assertIsNone(self.evt("PreToolUse", "gh run watch 1 --exit-status"))
        self.assertFalse(os.path.exists(ev.START_DIR))   # no duration for CI
        self.clock[0] = 1050.7
        row = self.evt("PostToolUse", "gh run watch 1 --exit-status", tool_response={"stdout": "SECRET_LOG"})
        self.assertEqual(row, {"v": 1, "kind": "ci", "ts": 1050, "repo": os.path.realpath(self.repo), "head": SHA[:7], "rc": 0})
        row = self.evt("PostToolUseFailure", "gh run view 1 --exit-status", error="Exit code 1\nX build failed")
        self.assertEqual(sorted(row), ["head", "kind", "rc", "repo", "ts", "v"])
        self.assertEqual(row["rc"], 1)
        self.assertEqual(self.rows(), [{"v": 1, "kind": "ci", "ts": 1050, "repo": os.path.realpath(self.repo), "head": SHA[:7], "rc": 0}, row])
        self.git.assert_not_called()
        self.assertIsNone(self.evt("PostToolUse", "gh run watch 1"))
        self.assertIsNone(self.evt("PostToolUseFailure", "gh run watch 1 --exit-status", error="Command timed out after 2m"))
        self.assertEqual(len(self.rows()), 2)   # unknown result: no false red

    def test_plugin_copy_identical(self):
        with open(os.path.join(ROOT, "hooks", "ev_hook.py"), "rb") as a, open(os.path.join(ROOT, "plugin", "hooks", "ev_hook.py"), "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_cd_target_sets_repo(self):
        other = os.path.join(self.d, "other")
        os.makedirs(os.path.join(other, ".git"))
        self.assertEqual(ev.classify("cd %s && cargo test" % other, self.repo)[2], os.path.realpath(other))
        self.assertEqual(ev.classify("npm test", os.path.join(self.repo, "sub"))[2], os.path.realpath(self.repo))

    def test_post_success_row(self):
        self.evt("PreToolUse", "npm test")
        self.clock[0] = 1012.5
        row = self.evt("PostToolUse", "npm test", tool_response={"stdout": "ok", "interrupted": False})
        self.assertEqual(self.rows(), [row])
        self.assertEqual(row, {"v": 1, "kind": "check", "ts": 1012, "mode": "hook-test",
                               "repo": os.path.realpath(self.repo), "head": SHA[:7], "dirty": False, "rc": 0,
                               "steps": [{"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 12.5}]})
        self.assertEqual(os.listdir(ev.START_DIR), [])   # start file consumed

    def test_failure_exit_code(self):
        self.git.return_value = " M a.py\n"
        row = self.evt("PostToolUseFailure", "./gradlew test", error="Exit code 2\nFAILED: 3 tests")
        self.assertEqual((row["rc"], row["steps"][0]["rc"], row["steps"][0]["secs"], row["dirty"]), (2, 2, 0, True))

    def test_failure_without_exit_code_writes_nothing(self):
        for err in ("Command timed out", "", None):
            self.assertIsNone(self.evt("PostToolUseFailure", "./gradlew test", error=err))
        self.assertEqual(self.rows(), [])   # unknown, not a red

    def test_dirty_unknown_is_null(self):
        self.git.return_value = None   # git timed out or failed
        self.assertIsNone(self.evt("PostToolUse", "npm test", tool_response={})["dirty"])
        self.assertIsNone(self.rows()[0]["dirty"])

    def test_interrupted_and_background_write_nothing(self):
        self.evt("PostToolUseFailure", "npm test", error="Exit code 130", is_interrupt=True)
        self.evt("PostToolUse", "npm test", tool_response={"interrupted": True})
        e = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_use_id": "t2", "cwd": self.repo,
             "tool_input": {"command": "npm test", "run_in_background": True}}
        ev.handle(e)
        ev.handle(dict(e, hook_event_name="PostToolUse"))
        self.assertEqual(self.rows(), [])
        self.assertFalse(os.path.exists(ev.START_DIR))

    def test_auto_backgrounded_writes_nothing(self):
        # Foreground command moved to the background mid-run: no run_in_background flag, response has backgroundTaskId.
        self.evt("PostToolUse", "npm test", tool_response={"backgroundTaskId": "b1", "timedOutAfterMs": 180000, "subagentCapApplied": True})
        self.assertEqual(self.rows(), [])

    def test_unmatched_touches_nothing(self):
        self.evt("PreToolUse", "ls -la")
        self.evt("PostToolUse", "ls -la")
        self.git.assert_not_called()
        self.assertFalse(os.path.exists(self.data))

    def test_pipeline_gate(self):
        pd = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(pd)
        with open(os.path.join(pd, "p.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "a", "gate": "make  test"}, {"title": "b", "gate": "./verify.sh"},
                                  {"title": "c", "gate": "scripts/check.sh --fast"}]}, f)
        self.assertEqual(self.evt("PostToolUse", "make test")["mode"], "gate-test")
        row = self.evt("PostToolUse", "./verify.sh")
        self.assertEqual((row["mode"], row["steps"][0]["name"]), ("gate-check", "gate"))
        self.assertIsNone(self.evt("PostToolUse", "scripts/check.sh --fast"))
        self.assertIsNone(self.evt("PostToolUse", "./other.sh"))

    def test_no_secret_in_row(self):
        self.evt("PostToolUseFailure", "pytest -k SECRET_TOKEN_abc", error="Exit code 1\nAPI_KEY=sk-live-xyz",
                 tool_response={"stdout": "password=hunter2"})
        with open(ev.EV_FILE, encoding="utf-8") as f:
            raw = f.read()
        for s in ("SECRET_TOKEN", "sk-live", "hunter2", "pytest", "API_KEY"):
            self.assertNotIn(s, raw)

    def test_malformed_stdin(self):
        for raw in ("", "{", "[1,2]", '{"tool_name":"Bash","hook_event_name":"PostToolUse","tool_input":7}'):
            out = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(raw)), contextlib.redirect_stdout(out):
                self.assertEqual(ev.main(), 0)
            self.assertEqual(out.getvalue(), "")
        self.assertEqual(self.rows(), [])

    def test_sweep_old_starts(self):
        os.makedirs(ev.START_DIR)
        old = os.path.join(ev.START_DIR, "old")
        open(old, "w", encoding="utf-8").close()
        os.utime(old, (0, 0))
        self.clock[0] = 10000.0
        self.evt("PreToolUse", "npm test", tuid="new")
        self.assertEqual(os.listdir(ev.START_DIR), ["new"])

    def test_git_safe_opts_match_gitinfo(self):
        with open(os.path.join(ROOT, "chouette", "gitinfo.py"), encoding="utf-8") as f:
            src = f.read().replace('"', "'")
        self.assertIn("GIT_SAFE_OPTS = %r" % ev.GIT_SAFE_OPTS, src)

    def test_filter_scan_matches_viewer(self):
        gf = chouette("git_filters")
        self.assertEqual(gf._HEAD.pattern.replace(b"(filter|hook)", b"filter"), ev._HEAD.pattern)
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        raw = b'[filter.Old]\n[FILTER "a b"]\n[filter "q\\"x"]\n[filter.X "y"]\n[filter ""]\n[core]\n[hook "h"]\n'
        with open(os.path.join(d, "config"), "wb") as f:
            f.write(raw)
        self.assertEqual({"filter." + n for n in ev.filter_names([d])}, set(gf.scan(raw)[0]) - {"hook.h"})

    def test_append_matches_evidence_rec(self):
        # The plugin ships hooks/ only, so the flock/rotate append is duplicated: keep it identical.
        self.assertEqual(inspect.getsource(ev.append), inspect.getsource(rec.append))
        self.assertEqual(inspect.getsource(ev._win_append), inspect.getsource(rec._win_append))
        self.assertEqual((ev.WIN_LOCK_TRIES, ev.WIN_LOCK_STEP), (rec.WIN_LOCK_TRIES, rec.WIN_LOCK_STEP))
        self.assertEqual((ev.EV_CAP, ev.EV_KEEP), (rec.EV_CAP, rec.EV_KEEP))
        self.assertEqual(chouette("harness_evidence").EV_KEEP, rec.EV_KEEP)   # the reader tells a rotated file by it


class RepoPrograms(unittest.TestCase):
    """Real git in a temp repo: a clean filter or ssh command set by the repo's own config never runs from the hook."""

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.marker = os.path.join(self.d, "MARKER")
        self.prog = "touch '%s'; cat" % self.marker
        env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(ev, "GIT_TIMEOUT", 20)):
            p.start()
            self.addCleanup(p.stop)
        self.repo = self.mk(os.path.join(self.d, "r"))

    def git(self, repo, *a):
        return subprocess.run(["git", "-C", repo] + list(a), check=True, capture_output=True).stdout.decode("utf-8").strip()

    def mk(self, repo):
        os.mkdir(repo)
        self.git(repo, "init", "-q")
        self.write(repo, "f.txt", "a\n")
        os.utime(os.path.join(repo, "f.txt"), (9, 9))   # older than the index: with a filter, a newer file is unknown
        self.git(repo, "add", "f.txt")
        self.git(repo, "commit", "-qm", "i")
        return repo

    def write(self, repo, rel, text):
        with open(os.path.join(repo, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def arm(self, repo, attrs=".gitattributes"):
        self.git(repo, "config", "filter.evil.clean", self.prog)
        self.write(repo, attrs, "* filter=evil\n")
        os.utime(os.path.join(repo, "f.txt"), (1, 1))   # same size, new mtime: git must hash the file

    def refused(self, repo, want=None):
        """The hook answers `want` (None = unknown) and runs nothing; then plain git does run the program (control)."""
        self.assertEqual(ev.git_status(repo), want)
        self.assertFalse(os.path.exists(self.marker))
        subprocess.run(["git", "-C", repo, "status", "--porcelain", "-uno"], capture_output=True,
                       env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
        self.assertTrue(os.path.exists(self.marker))
        os.remove(self.marker)

    def test_clean_filter_not_run(self):
        self.arm(self.repo)
        self.write(self.repo, "f.txt", "b\n")
        self.git(self.repo, "config", "hook.x.command", "touch '%s'" % self.marker)   # git 2.54: status fires no hook
        self.git(self.repo, "config", "hook.x.event", "post-index-change")
        self.refused(self.repo)

    def test_row_says_unknown_not_clean(self):
        self.arm(self.repo)
        self.write(self.repo, "f.txt", "b\n")
        with mock.patch.object(ev, "EV_FILE", os.path.join(self.d, "ev.jsonl")), \
                mock.patch.object(ev, "START_DIR", os.path.join(self.d, "st")):
            row = ev.handle({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_use_id": "t1", "cwd": self.repo,
                             "tool_input": {"command": "npm test"}, "tool_response": {}})
        self.assertIsNone(row["dirty"])
        self.assertEqual((row["rc"], len(row["head"])), (0, 7))
        self.assertFalse(os.path.exists(self.marker))

    def test_info_attributes_not_run(self):
        self.arm(self.repo, os.path.join(".git", "info", "attributes"))
        self.refused(self.repo)

    def test_included_config_not_run(self):
        self.arm(self.repo)
        cfg = os.path.join(self.repo, ".git", "config")
        shutil.copy(cfg, os.path.join(self.repo, "x.cfg"))
        self.git(self.repo, "config", "--remove-section", "filter.evil")
        self.git(self.repo, "config", "include.path", "../x.cfg")
        self.refused(self.repo)

    def test_linked_worktree_not_run(self):
        wt = os.path.join(self.d, "wt")
        self.git(self.repo, "worktree", "add", "-q", wt)
        self.assertEqual(ev.git_status(wt), "")
        self.arm(wt)
        self.refused(wt)

    def test_root_as_bare_repo_not_run(self):
        self.arm(self.repo)
        self.git(self.repo, "config", "core.worktree", self.repo)
        g = os.path.join(self.repo, ".git")
        for n in os.listdir(g):
            shutil.move(os.path.join(g, n), os.path.join(self.repo, n))
        self.refused(self.repo)

    def test_parent_repo_not_read(self):
        self.arm(self.repo)
        sub = os.path.join(self.repo, "sub")
        os.makedirs(os.path.join(sub, ".git"))   # not a repository: git would go up
        self.refused(sub)

    @unittest.skipIf(os.name == "nt", "no ':' in Windows file names")
    def test_parent_repo_not_read_past_a_colon_or_its_worktree_setting(self):
        sub = os.path.join(self.repo, "a:b", "in")      # ":" splits GIT_CEILING_DIRECTORIES
        os.makedirs(os.path.join(sub, ".git"))
        self.arm(self.repo)
        self.refused(sub)
        self.git(self.repo, "config", "core.worktree", sub)     # the parent's git dir, but `sub` is its work tree top
        self.assertIsNone(ev.git_status(sub))
        self.assertFalse(os.path.exists(self.marker))

    def _submodule(self):
        sub = self.mk(os.path.join(self.repo, "sub"))
        self.git(self.repo, "add", "sub")
        self.git(self.repo, "commit", "-qm", "s")
        return sub

    def test_submodule_filter_not_run(self):
        sub = self._submodule()
        self.arm(sub)
        self.refused(self.repo)
        self.write(self.repo, "f.txt", "changed\n")
        self.assertIn("f.txt", ev.git_status(self.repo))
        self.assertFalse(os.path.exists(self.marker))

    def test_submodule_clean_dirty_unknown(self):
        sub = self._submodule()
        self.assertEqual(ev.git_status(self.repo), "")
        self.write(sub, "f.txt", "b\n")
        self.assertIn("sub", ev.git_status(self.repo))
        self.git(sub, "checkout", "-q", "f.txt")
        self.git(sub, "config", "include.path", "x.cfg")
        self.assertIsNone(ev.git_status(self.repo))
        rmtree_force(sub)
        os.mkdir(sub)                                     # not checked out
        self.assertEqual(ev.git_status(self.repo), "")

    def test_local_filter_clean_is_known(self):
        """`git lfs install --local`: files as committed are clean; an edit seen only without the filter is unknown."""
        self.git(self.repo, "config", "filter.lfs.clean", self.prog)
        self.git(self.repo, "config", "filter.lfs.process", "touch '%s'; exit 1" % self.marker)
        self.git(self.repo, "config", "filter.lfs.required", "true")
        self.write(self.repo, os.path.join(".git", "info", "attributes"), "* filter=lfs\n")
        self.assertEqual(ev.git_status(self.repo), "")
        os.utime(os.path.join(self.repo, "f.txt"), (1, 1))
        self.assertIsNone(ev.git_status(self.repo))       # ⚠a touched file: its filtered content could differ, see below
        self.write(self.repo, "f.txt", "b\n")
        self.assertIsNone(ev.git_status(self.repo))
        self.assertFalse(os.path.exists(self.marker))
        os.remove(os.path.join(self.repo, "f.txt"))
        self.assertIn(" D f.txt", ev.git_status(self.repo))
        self.assertFalse(os.path.exists(self.marker))

    @unittest.skipUnless(shutil.which("tr"), "tr not installed")
    def test_edit_that_equals_the_stored_blob_is_not_clean(self):
        """A filter that changes its own output: the edited file holds the blob's bytes, so without the filter it looks clean."""
        self.git(self.repo, "config", "filter.r.clean", "tr a-z n-za-m")
        self.write(self.repo, os.path.join(".git", "info", "attributes"), "f.txt filter=r\n")
        self.write(self.repo, "f.txt", "hello\n")
        os.utime(os.path.join(self.repo, "f.txt"), (9, 9))   # older than the index, else git compares contents
        self.git(self.repo, "add", "f.txt")
        self.git(self.repo, "commit", "-qm", "r")
        self.assertEqual(ev.git_status(self.repo), "")
        self.write(self.repo, "f.txt", "uryyb\n")
        os.utime(os.path.join(self.repo, "f.txt"), (1, 1))
        self.assertIn("f.txt", self.git(self.repo, "status", "--porcelain", "-uno"))
        self.assertIsNone(ev.git_status(self.repo))
        # Every stat equal and the file as new as the index: git compares contents, so diff-files says nothing either.
        f, ix = os.path.join(self.repo, "f.txt"), os.path.join(self.repo, ".git", "index")
        self.git(self.repo, "config", "core.trustctime", "false")
        self.write(self.repo, "f.txt", "hello\n")
        os.utime(f, (99, 99))
        self.git(self.repo, "add", "f.txt")
        self.write(self.repo, "f.txt", "uryyb\n")
        os.utime(f, (99, 99))
        os.utime(ix, (99, 99))
        self.assertIn("f.txt", self.git(self.repo, "--no-optional-locks", "status", "--porcelain", "-uno"))
        self.assertIsNone(ev.git_status(self.repo))

    def test_work_tree_elsewhere_is_unknown(self):
        other = os.path.join(self.d, "copy")
        shutil.copytree(self.repo, other, ignore=shutil.ignore_patterns(".git"))
        self.git(self.repo, "config", "core.worktree", other)
        self.write(self.repo, "f.txt", "edited\n")
        self.assertIsNone(ev.git_status(self.repo))

    def _partial(self, **cfg):
        """A partial clone whose rename detection wants a missing blob."""
        for k, v in dict({"core.repositoryformatversion": "1", "extensions.partialClone": "origin",
                          "remote.origin.promisor": "true"}, **cfg).items():
            self.git(self.repo, "config", k, v)
        blob = self.git(self.repo, "rev-parse", "HEAD:f.txt")
        self.git(self.repo, "mv", "f.txt", "g.txt")
        self.write(self.repo, "g.txt", "a\nb\n")
        self.git(self.repo, "add", "g.txt")
        remove_force(os.path.join(self.repo, ".git", "objects", blob[:2], blob[2:]))

    def test_partial_clone_ssh_command_not_run(self):
        self._partial(**{"remote.origin.url": "ssh://host.invalid/r", "core.sshCommand": "touch '%s'; false" % self.marker})
        self.refused(self.repo)

    def test_partial_clone_bundle_uri_helper_not_run(self):
        """fetch.bundleURI is handled before the protocol check; a proxy user without a password asks the helper, offline."""
        self._partial(**{"remote.origin.url": "https://127.0.0.1:1/r", "fetch.bundleURI": "https://127.0.0.1:1/b",
                         "http.proxy": "http://u@127.0.0.1:1", "credential.helper": "!touch '%s'; :" % self.marker})
        self.refused(self.repo)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFOs are POSIX only")
    def test_fifo_files_do_not_block(self):
        def timed(fn, *a):
            out = []
            t = threading.Thread(target=lambda: out.append(fn(*a)), daemon=True)
            t.start()
            t.join(10)
            self.assertTrue(out, "blocked on a FIFO")
            return out[0]
        d = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(d)
        self.write(d, "ok.json", '{"stages": [{"gate": "make  x"}]}')
        self.write(d, "big.json", " " * (ev.READ_MAX + 1))
        os.mkfifo(os.path.join(d, "x.json"))
        self.assertEqual(timed(ev.gates, self.repo), {"make x"})
        os.remove(os.path.join(self.repo, ".git", "HEAD"))
        os.mkfifo(os.path.join(self.repo, ".git", "HEAD"))
        self.assertEqual(timed(ev.head_of, self.repo), "")

    def test_ordinary_repo_still_answers(self):
        os.mkdir(os.path.join(self.repo, "config"))   # a folder of that name is not git config
        self.assertEqual(ev.git_status(self.repo), "")
        self.write(self.repo, "f.txt", "b\n")
        self.assertIn("f.txt", ev.git_status(self.repo))


if __name__ == "__main__":
    unittest.main()
