"""chouette/session_changes.py + file_hist.sid_files/last_sid + git_view.git_diff `path` (Overview «Changes» pane, R1-R4).

No live data: the repo is a temp dir, git (`session_changes._git_run`, `git_view._git_run`), the visible row
(`_row_of`/`_roots`), the session start and the file-history store (`file_hist._FH`) are faked; `now` is passed in.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests import _clock
from tests._clock import NOW
from tests._load import load, chouette

load()
sc = chouette("session_changes")
fh = chouette("file_hist")
gv = chouette("git_view")
gi = chouette("gitinfo")
sv = chouette("sess_verdict")

SID = "11111111-aaaa-bbbb-cccc-000000000001"
SID2 = "22222222-aaaa-bbbb-cccc-000000000002"
SID3 = "33333333-aaaa-bbbb-cccc-000000000003"
BASE = "4b1e9d07c2a35f6e8d90b1a2c3d4e5f60718293a"
MARK = "BODY-MARKER-9c1e"
TOP_KEYS = {"ok", "partial", "repos", "cut"}
REPO_KEYS = {"root", "proj", "base", "kind", "files", "err"}
FILE_KEYS = {"rel", "st", "add", "del", "untr", "bin", "t", "sec", "same"}


def cp(out="", rc=0):
    return subprocess.CompletedProcess([], rc, out, "")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sc-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "repo")
        self.other = os.path.join(self.tmp, "other")
        for d in (self.repo, self.other):
            os.makedirs(os.path.join(d, ".git"))
            os.makedirs(os.path.join(d, "src"))
        saved = dict(fh._FH)
        self.addCleanup(lambda: (fh._FH.clear(), fh._FH.update(saved)))
        fh._FH.clear()
        fh._FH.update(fh._fresh())
        fh._FH.update(loaded=True, partial=False)
        sc._OVC_CACHE.clear()
        self.addCleanup(sc._OVC_CACHE.clear)
        roots = (self.repo, self.other)
        groot = lambda d: next((r for r in roots if d == r or d.startswith(r + os.sep)), "")   # noqa: E731
        self._p(fh, "_git_root", groot)
        self._p(gi, "_git_root", groot)          # write_repos._root_of (recorded_roots' bound) reads gitinfo's
        self._p(gi, "_PATH_RE", gi._path_re(os.path.dirname(self.tmp)))   # temp repos pass the home-parent bound
        self._p(gi, "_HOME", os.path.join(self.tmp, "home"))
        self.row = {"sid": SID, "cwd": self.repo, "repos": [self.repo]}
        self._p(sc, "_row_of", lambda sid: self.row if self.row and sid == SID else None)
        self._p(sc, "_roots", lambda r: {self.repo})
        self._p(sc.sessions, "sessions_rows", lambda *a: [self.row] if self.row else [])
        self._p(gv, "sessions_rows", lambda *a: [self.row] if self.row else [])
        self._p(sv.live_probe, "_sid_transcript", lambda sid: "")   # no transcript: no Bash changes
        self.start = NOW - 3600
        self._p(sc, "_session_start", lambda cwd, sid: self.start)
        self.calls, self.diff_out, self.untr_out, self.ancestor = [], "", "", True
        self.git_roots = []
        self._p(sc.git_wt, "main_of", lambda p, tick=None: "")   # no worktrees unless a test says so
        self.ign_out = ""
        self.fail = None

        def run(root, args, timeout, wait=None):
            self.calls.append(list(args))
            self.git_roots.append(root)
            if self.fail == "timeout":
                raise subprocess.TimeoutExpired("git", timeout)
            if args[0] == "rev-list":
                return cp(BASE + "\n")
            if args[0] == "diff":
                return cp("", 128) if self.fail == "rc" else cp(self.diff_out)
            if args[0] == "ls-files":
                return cp(self.ign_out if "--ignored" in args else self.untr_out)
            return cp("", 1)

        def gv_run(root, args, timeout, wait=None):
            self.calls.append(list(args))
            if args[0] == "merge-base":
                return cp("", 0 if self.ancestor else 1)
            if args[0] == "ls-files":
                return cp(self.untr_out)
            return cp("")
        self._p(sc, "_git_run", run)
        self._p(gv, "_git_run", gv_run)

    def _p(self, mod, name, val):
        p = mock.patch.object(mod, name, val)
        p.start()
        self.addCleanup(p.stop)

    def rec(self, path, t, sid=SID, aid="main"):
        k = "%016x" % (len(fh._FH["keys"]) + 1)
        fh._add(path, (t, sid, aid, "", "", "", self.repo, k))

    def diffs(self):
        return [c for c in self.calls if c[0] == "diff"]


class SidFiles(Base):
    def test_r3_only_own_sid_in_shared_repo(self):
        a, b = os.path.join(self.repo, "src", "a.py"), os.path.join(self.repo, "src", "b.py")
        self.rec(a, NOW - 100)
        self.rec(a, NOW - 50, aid="sub1")        # own subagent counts for the session
        self.rec(b, NOW - 40, sid=SID2)          # another session, same repo
        self.rec(os.path.join(self.repo, "old.py"), NOW - 8 * 86400)   # outside the 7-day window
        got, partial, first = fh.sid_files(SID, NOW)
        self.assertEqual(got, {a: NOW - 50})
        self.assertEqual(first, NOW - 100)
        self.assertFalse(partial)

    def test_r3_last_sid_counted_before_cut(self):
        self.rec(os.path.join(self.repo, "a.py"), NOW - 10)
        self.rec(os.path.join(self.repo, "b.py"), NOW - 500, sid=SID2)
        with mock.patch.object(fh, "FH_LIST_MAX", 1):
            code, out = fh.files_list(NOW)
        self.assertEqual(code, 200)
        self.assertEqual(out["cut"], 1)
        self.assertEqual(out["last_sid"], {SID: NOW - 10, SID2: NOW - 500})

    def test_r3_sids_files_one_pass_matches_sid_files(self):
        a = os.path.join(self.repo, "a.py")
        self.rec(a, NOW - 30)
        self.rec(a, NOW - 20, aid="sub1")
        self.rec(os.path.join(self.repo, "b.py"), NOW - 500, sid=SID2)
        self.rec(os.path.join(self.repo, "old.py"), NOW - 8 * 86400)
        allp, partial, first = fh.sids_files(NOW)
        for s in (SID, SID2):
            got, _p, f1 = fh.sid_files(s, NOW)
            self.assertEqual((allp[s], first[s]), (got, f1))
        self.assertFalse(partial)

    def test_r3_todo_sid_labels_read_only_newest(self):
        td = chouette("todo")
        led = os.path.join(self.tmp, "todo")
        self._p(td, "LEDGER_DIR", led)
        store = {"v": 2, "repo": self.repo, "seq": 3, "items": [
            {"id": 1, "s": "x", "t": "Old task", "sid": SID, "add": NOW - 900, "done": NOW - 800},
            {"id": 2, "s": "~", "t": "Newest task", "sid": SID, "add": NOW - 700, "start": NOW - 100},
            {"id": 3, "s": " ", "t": "Person's item", "sid": "", "add": NOW - 50}]}
        os.makedirs(led)
        with open(td._ledger_path(self.repo), "w", encoding="utf-8") as f:
            json.dump(store, f)
        before = sorted(os.listdir(led))
        self.assertEqual(td.sid_labels([self.repo, self.other, ""]), {SID: "Newest task"})
        self.assertEqual(sorted(os.listdir(led)), before)                      # read-only: no import file written for `other`


class Changes(Base):
    def test_r3_roots_outside_row_dropped(self):
        self.rec(os.path.join(self.repo, "src", "a.py"), NOW - 10)
        self.rec(os.path.join(self.other, "x.py"), NOW - 5)
        self.diff_out = ":100644 100644 aaa bbb M\0src/a.py\0" + "3\t1\tsrc/a.py\0"
        code, out = sc.session_changes(SID, NOW)
        self.assertEqual(code, 200)
        self.assertEqual([r["root"] for r in out["repos"]], [self.repo])
        f = out["repos"][0]["files"][0]
        self.assertEqual((f["rel"], f["st"], f["add"], f["del"], f["same"]), ("src/a.py", "M", 3, 1, False))

    def test_r3_start_base_and_literal_pathspec(self):
        self.rec(os.path.join(self.repo, "src", "a*.py"), NOW - 10)
        self.diff_out = "2\t0\tsrc/a*.py\0"
        code, out = sc.session_changes(SID, NOW)
        r = out["repos"][0]
        self.assertEqual((r["kind"], r["base"]), ("start", BASE))
        rl = next(c for c in self.calls if c[0] == "rev-list")
        self.assertIn("--before=@%d" % int(self.start), rl)
        d = self.diffs()[0]
        self.assertEqual(d[:3], ["diff", "-M", BASE])
        self.assertEqual(d[d.index("--") + 1:], [":(literal)src/a*.py"])
        ls = next(c for c in self.calls if c[0] == "ls-files")
        self.assertEqual(ls[ls.index("--") + 1:], [":(literal)src/a*.py"])

    def test_r3_non_ancestor_base_falls_back_to_head(self):
        self.ancestor = False
        self.rec(os.path.join(self.repo, "a.py"), NOW - 10)
        self.diff_out = "1\t1\ta.py\0"
        _code, out = sc.session_changes(SID, NOW)
        r = out["repos"][0]
        self.assertEqual((r["kind"], r["base"]), ("head", ""))
        self.assertEqual(self.diffs()[0][2], "HEAD")

    def test_r3_untracked_counted(self):
        with open(os.path.join(self.repo, "src", "new.py"), "w", encoding="utf-8") as f:
            f.write("a\nb\nc\n")
        self.rec(os.path.join(self.repo, "src", "new.py"), NOW - 10)
        self.untr_out = "src/new.py\0"
        _code, out = sc.session_changes(SID, NOW)
        f = out["repos"][0]["files"][0]
        self.assertEqual((f["st"], f["add"], f["del"], f["untr"], f["same"]), ("A", 3, 0, True, False))

    def test_r3_secret_untracked_never_read(self):
        self.rec(os.path.join(self.repo, ".env"), NOW - 10)
        self.untr_out = ".env\0"
        _code, out = sc.session_changes(SID, NOW)
        f = out["repos"][0]["files"][0]
        self.assertTrue(f["sec"])
        self.assertIsNone(f["add"])           # unknown, not 0

    def test_r3_no_net_change_kept_as_same(self):
        self.rec(os.path.join(self.repo, "a.py"), NOW - 10)
        self.rec(os.path.join(self.repo, "b.py"), NOW - 20)
        self.diff_out = "4\t2\ta.py\0"
        _code, out = sc.session_changes(SID, NOW)
        fs = {f["rel"]: f for f in out["repos"][0]["files"]}
        self.assertEqual(set(fs), {"a.py", "b.py"})
        self.assertEqual((fs["b.py"]["same"], fs["b.py"]["add"], fs["b.py"]["del"]), (True, 0, 0))
        self.assertFalse(fs["a.py"]["same"])

    def test_git_timeout_is_unknown_not_empty(self):
        self.rec(os.path.join(self.repo, "a.py"), NOW - 10)
        self.fail = "timeout"
        _code, out = sc.session_changes(SID, NOW)
        r = out["repos"][0]
        self.assertIsNone(r["files"])
        self.assertEqual(r["err"], "timeout")

    def test_git_error_is_unknown_not_empty(self):
        self.rec(os.path.join(self.repo, "a.py"), NOW - 10)
        self.fail = "rc"
        _code, out = sc.session_changes(SID, NOW)
        self.assertIsNone(out["repos"][0]["files"])
        self.assertIn("err", out["repos"][0])

    def test_bad_sid_400_unknown_404(self):
        for bad in ("", "../etc", "zz" * 10, None, "a" * 80):
            self.assertEqual(sc.session_changes(bad, NOW)[0], 400)
        self.assertEqual(sc.session_changes(SID2, NOW)[0], 404)

    def test_r3_ended_session_answers_from_records(self):
        self.row = None
        self.rec(os.path.join(self.other, "x.py"), NOW - 900)
        self.rec(os.path.join(self.other, "y.py"), NOW - 30)
        self.diff_out = "1\t0\tx.py\0"
        code, out = sc.session_changes(SID, NOW)
        self.assertEqual(code, 200)
        self.assertEqual([r["root"] for r in out["repos"]], [self.other])
        self.assertEqual(len(out["repos"][0]["files"]), 2)
        rl = next(c for c in self.calls if c[0] == "rev-list")
        self.assertIn("--before=@%d" % int(NOW - 900), rl)   # earliest recorded edit = start

    def test_cut_keeps_newest(self):
        for i in range(3):
            self.rec(os.path.join(self.repo, "f%d.py" % i), NOW - 100 + i)
        with mock.patch.object(sc, "OVC_FILES_MAX", 2):
            _code, out = sc.session_changes(SID, NOW)
        self.assertEqual(out["cut"], 1)
        self.assertEqual([f["rel"] for f in out["repos"][0]["files"]], ["f2.py", "f1.py"])

    def test_r4_reply_keys_allow_list_no_diff_text(self):
        self.rec(os.path.join(self.repo, "src", "a.py"), NOW - 10)
        self.diff_out = ":100644 100644 aaa bbb M\0src/a.py\0" + "3\t1\tsrc/a.py\0"
        _code, out = sc.session_changes(SID, NOW)
        self.assertLessEqual(set(out), TOP_KEYS)
        for r in out["repos"]:
            self.assertLessEqual(set(r), REPO_KEYS)
            for f in r["files"]:
                self.assertEqual(set(f) - {"ign"}, FILE_KEYS)   # `ign` is optional, present only when true
                self.assertIs(f.get("ign", True), True)
        blob = json.dumps(out)
        self.assertNotIn("@@", blob)
        self.assertNotIn(MARK, blob)

    def test_r3_rename_old_path_not_same(self):
        self.rec(os.path.join(self.repo, "old.py"), NOW - 30)
        self.rec(os.path.join(self.repo, "new.py"), NOW - 10)
        self.diff_out = ":100644 100644 a b R090\0old.py\0new.py\0" + "2\t1\t\0old.py\0new.py\0"
        _code, out = sc.session_changes(SID, NOW)
        fs = {f["rel"]: f for f in out["repos"][0]["files"]}
        self.assertEqual((fs["new.py"]["st"], fs["new.py"]["add"], fs["new.py"]["same"]), ("R", 2, False))
        self.assertEqual((fs["old.py"]["st"], fs["old.py"]["add"], fs["old.py"]["same"]), ("R", None, False))

    def test_r3_ignored_file_flagged_not_same(self):
        self.rec(os.path.join(self.repo, "build.log"), NOW - 10)
        self.rec(os.path.join(self.repo, "a.py"), NOW - 20)
        self.ign_out = "build.log\0"
        _code, out = sc.session_changes(SID, NOW)
        fs = {f["rel"]: f for f in out["repos"][0]["files"]}
        f = fs["build.log"]
        self.assertEqual((f["ign"], f["same"], f["add"], f["del"]), (True, False, None, None))
        self.assertNotIn("ign", fs["a.py"])
        self.assertTrue(fs["a.py"]["same"])
        ig = next(c for c in self.calls if c[0] == "ls-files" and "--ignored" in c)
        self.assertEqual(ig[ig.index("--") + 1:], [":(literal)a.py", ":(literal)build.log"])

    def test_parse_rename_and_binary(self):
        raw = ":100644 100644 a b R090\0old.py\0new.py\0:100644 100644 a b M\0img.png\0"
        num = "2\t1\t\0old.py\0new.py\0-\t-\timg.png\0"
        got = sc._parse(raw + num)
        self.assertEqual(got["new.py"]["st"], "R")
        self.assertTrue(got["img.png"]["bin"])


class DiffPath(Base):
    def setUp(self):
        super().setUp()
        self.argv = []
        self._p(gv, "sessions_rows", lambda: [{"cwd": self.repo, "repos": [self.repo]}])

        def run(root, args, timeout, wait=None):
            self.argv.append(list(args))
            return cp("")

        def capped(root, args, timeout, cap, wait=None):
            self.argv.append(list(args))
            return "", 0
        self._p(gv, "_git_run", run)
        self._p(gv, "_git_run_capped", capped)

    def test_r4_path_appends_literal_pathspec(self):
        out = gv.git_diff(self.repo, "work", path="src/a b*.py")
        self.assertTrue(out["ok"])
        ds = [a for a in self.argv if a[0] == "diff"]
        self.assertEqual(len(ds), 3)
        for a in ds:
            self.assertEqual(a[-2:], ["--", ":(literal)src/a b*.py"])

    def test_r4_refused_paths(self):
        for bad in (":(glob)**", "a\0b", os.path.abspath(os.sep + "etc"), "/x", "x" * 4097):
            self.argv.clear()
            out = gv.git_diff(self.repo, "work", path=bad)
            self.assertFalse(out["ok"], bad)
            self.assertEqual([a for a in self.argv if a[0] == "diff"], [])


class RecordedRoots(Base):
    """R3: an ended session's repo opens in git_diff only while file history holds an edit there (7 days)."""
    def setUp(self):
        super().setUp()
        self._p(gv, "sessions_rows", lambda: [])
        self._p(gv, "_git_run", lambda root, args, timeout, wait=None: cp(""))
        self._p(gv, "_git_run_capped", lambda root, args, timeout, cap, wait=None: ("", 0))

    def diff(self, cwd):
        with _clock.frozen(fh):
            return gv.git_diff(cwd, "work", path="x.py")

    def test_r3_recorded_root_within_window_allowed(self):
        self.rec(os.path.join(self.other, "x.py"), NOW - 3600)
        self.assertTrue(self.diff(self.other)["ok"])
        self.assertEqual(fh.recorded_roots(NOW), {self.other, os.path.realpath(self.other)})

    def test_r3_recorded_root_older_than_window_refused(self):
        self.rec(os.path.join(self.other, "x.py"), NOW - fh.FH_KEEP_S - 60)
        self.assertFalse(self.diff(self.other)["ok"])

    def test_r3_file_expand_same_allow_list(self):
        self.rec(os.path.join(self.other, "x.py"), NOW - 3600)
        with _clock.frozen(fh):
            self.assertTrue(gv.git_file_diff(self.other, "x.py", "work")["ok"])
        fh._FH.update(fh._fresh())
        fh._FH.update(loaded=True, partial=False)
        self.rec(os.path.join(self.other, "x.py"), NOW - fh.FH_KEEP_S - 60)
        with _clock.frozen(fh):
            out = gv.git_file_diff(self.other, "x.py", "work")
        self.assertFalse(out["ok"])
        self.assertIn("Only repositories", out["msg"])

    def test_r3_home_and_fs_root_add_no_root(self):
        home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(home, ".git"))
        self._p(gi, "_git_root", lambda d: home if d.startswith(home) else (os.sep if d.startswith(os.sep + "etc") else ""))
        self.rec(os.path.join(home, "notes.md"), NOW - 60)
        self.rec(os.path.join(os.sep + "etc", "hosts"), NOW - 60)
        self.assertEqual(fh.recorded_roots(NOW), set())

    def test_r3_root_in_neither_refused(self):
        self.rec(os.path.join(self.other, "x.py"), NOW - 3600)
        self.assertFalse(self.diff(self.repo)["ok"])
        self.assertFalse(self.diff(os.path.join(self.tmp, "nowhere"))["ok"])


class Projects(Base):
    """Index (?index=1) and project list (?root=): counts = the rows the lists show; project base = earliest session start."""
    def setUp(self):
        super().setUp()
        self.rec(os.path.join(self.repo, "src", "a.py"), NOW - 30)
        self.rec(os.path.join(self.repo, "b.py"), NOW - 20, aid="sub1")
        self.rec(os.path.join(self.other, "y.py"), NOW - 25)            # outside SID's row roots: never a row, never counted
        self.rec(os.path.join(self.repo, "b.py"), NOW - 60, sid=SID2)   # ended session (no row): recorded roots
        self.rec(os.path.join(self.repo, "c.py"), NOW - 7000, sid=SID2)
        self.rec(os.path.join(self.other, "x.py"), NOW - 50, sid=SID2)
        self.labs = {SID: "Fix the cart total api_key=sk-live-abcdef1234567890abcd"}  # gitleaks:allow (masking fixture)
        self._p(sc.todo, "sid_labels", lambda repos: self.labs)

    def rows(self, out):
        return sum(len(r["files"]) for r in out["repos"])

    def test_r2_index_counts_equal_list_rows(self):
        code, ix = sc.changes_index(NOW)
        self.assertEqual(code, 200)
        pj = {p["root"]: p for p in ix["projects"]}
        self.assertEqual(list(pj), [self.repo, self.other])                   # newest edit first
        self.assertEqual({k: v for k, v in pj[self.repo].items() if k != "sessions"},
                         {"root": self.repo, "proj": "repo", "t": NOW - 20, "n": 3})
        ss = {s["sid"]: s for s in pj[self.repo]["sessions"]}
        self.assertEqual({k: ss[SID][k] for k in ("t", "n", "top")}, {"t": NOW - 20, "n": 2, "top": "b.py"})
        self.assertNotIn("sk-live-abcdef1234567890abcd", ss[SID]["todo"])  # masked model-written label
        self.assertNotIn("todo", ss[SID2])
        for s in ss.values():
            self.assertLessEqual(set(s), {"sid", "t", "n", "top", "todo"})   # rule 1: labels and counts only
        for sid in (SID, SID2):                                             # session count = its list's rows
            self.assertEqual(ss[sid]["n"], self.rows(sc.session_changes(sid, NOW)[1]))
        for root, p in pj.items():                                          # project count = its list's rows
            self.assertEqual(p["n"], self.rows(sc.project_changes(root, NOW)[1]))
        self.assertEqual([s["sid"] for s in pj[self.other]["sessions"]], [SID2])

    def test_r3_project_files_tagged_base_earliest_start(self):
        self.start = NOW - 3600
        code, out = sc.project_changes(self.repo, NOW)
        self.assertEqual(code, 200)
        fs = {f["rel"]: f["sids"] for f in out["repos"][0]["files"]}
        self.assertEqual(fs, {"src/a.py": [SID], "b.py": sorted([SID, SID2]), "c.py": [SID2]})
        rl = next(c for c in self.calls if c[0] == "rev-list")
        self.assertIn("--before=@%d" % (NOW - 7000), rl)                    # SID2's oldest edit is before SID's transcript start
        self.calls.clear()
        sc._OVC_CACHE.clear()
        self.start = NOW - 9000
        sc.project_changes(self.repo, NOW)
        self.assertIn("--before=@%d" % (NOW - 9000), next(c for c in self.calls if c[0] == "rev-list"))

    def test_r3_project_root_guarded(self):
        for bad in ("", "rel/path", "/a\0b", "/" + "x" * 5000, None, 3):
            self.assertEqual(sc.project_changes(bad, NOW)[0], 400, repr(bad))
        self.assertEqual(sc.project_changes(os.path.join(self.tmp, "nowhere"), NOW)[0], 404)
        self.assertEqual(self.calls, [])                                    # no git for a refused root

    def test_r3_project_list_says_when_sessions_were_cut(self):
        with mock.patch.object(sc, "OVC_IX_SESS_MAX", 0):
            _c, out = sc.project_changes(self.repo, NOW)
        self.assertEqual(out["cut"], 1)              # SID2 dropped by the cap: its files may be missing
        _c, out = sc.project_changes(self.repo, NOW)
        self.assertNotIn("cut", out)

    def test_r2_index_cap_keeps_live(self):
        with mock.patch.object(sc, "OVC_IX_SESS_MAX", 0):
            _c, ix = sc.changes_index(NOW)
        self.assertEqual(ix["cut"], 1)
        self.assertEqual({s["sid"] for p in ix["projects"] for s in p["sessions"]}, {SID})   # the live one stays


class BashTests(Base):
    """Test files changed through Bash (sess_verdict.bash_test_files): the live session's records are given, the rule is the real one."""
    def setUp(self):
        super().setUp()
        self.a, self.b = (os.path.join(self.repo, "tests", n) for n in ("test_a.py", "test_b.py"))
        self.rec(os.path.join(self.repo, "src", "a.py"), NOW - 300)
        self.recs, self.asked = [], []
        self._p(sv.live_probe, "_sid_transcript", lambda sid: "/t/%s.jsonl" % sid)
        self._p(sv.write_repos, "session_tests", lambda fp, cwd, old=False: self.asked.append((fp, cwd, old)) or self.recs)
        self._p(sv.write_repos, "_WR_IGN", sv.write_repos.BoundedMemo(64))
        self._p(gi, "_git_run", lambda root, args, *a, **k: cp("\n".join(x for x in args[2:] if x.startswith("build/")), 0))
        self._p(sc.todo, "sid_labels", lambda repos: {})

    def listed(self):
        """({file: sids} of the project list), after checking that the index, the session list and the project list agree."""
        ix, one, pj = sc.changes_index(NOW)[1], sc.session_changes(SID, NOW)[1], sc.project_changes(self.repo, NOW)[1]
        self.assertEqual({one["partial"], pj["partial"]}, {self.partial})
        p = next(p for p in ix["projects"] if p["root"] == self.repo)
        self.assertEqual((ix["partial"], {s["sid"] for s in p["sessions"] if s.get("partial")}), (fh._FH["partial"], {SID} if self.recs is None else set()))
        n = {s["sid"]: s["n"] for s in p["sessions"]}
        files = {f["rel"]: f["sids"] for f in pj["repos"][0]["files"]}
        mine = [f["rel"] for r in one["repos"] for f in r["files"]]
        self.assertEqual((n[SID], p["n"]), (len(mine), len(files)))
        self.assertEqual(sorted(mine), sorted(rel for rel, sids in files.items() if SID in sids))
        return files

    partial = False

    def test_bash_test_file_listed_and_counted(self):
        self.recs = [(NOW - 200, NOW - 190, self.a, True), (NOW - 100, NOW - 90, self.a, True), (NOW - 150, NOW - 140, os.path.join(self.repo, "src", "a.py"), True)]
        self.assertEqual(self.listed(), {"src/a.py": [SID], "tests/test_a.py": [SID]})
        self.assertEqual({old for _f, _c, old in self.asked}, {False})        # older subagent files are not read for this list
        self.diff_out = ":100644 100644 aaa bbb M\0tests/test_a.py\0" + "3\t1\ttests/test_a.py\0"
        sc._OVC_CACHE.clear()
        f = sc.session_changes(SID, NOW)[1]["repos"][0]["files"][0]
        self.assertEqual((f["rel"], f["add"], f["del"], f["t"]), ("tests/test_a.py", 3, 1, NOW - 100))
        self.assertLessEqual(set(f), FILE_KEYS)
        self.rec(self.a, NOW - 50)                                            # also by an edit tool: one row, the newest time
        self.assertEqual(self.listed(), {"src/a.py": [SID], "tests/test_a.py": [SID]})
        self.assertEqual(sc.session_changes(SID, NOW)[1]["repos"][0]["files"][0]["t"], NOW - 50)

    def test_session_with_bash_changes_only(self):
        fh._FH["by_p"].clear()
        self.recs, self.start = [(NOW - 200, NOW - 190, self.a, True), (NOW - 100, NOW - 90, self.a, True)], 0
        self.assertEqual(self.listed(), {"tests/test_a.py": [SID]})
        self.assertIn("--before=@%d" % (NOW - 200), next(c for c in self.calls if c[0] == "rev-list"))   # no transcript start: the oldest change
        # its diff opens through the same allow-list; a root that is refused there is not listed
        self.assertEqual(fh.recorded_roots(NOW), set())
        self.assertTrue(gv._diff_repo_ok(self.repo))
        self.row = dict(self.row, cwd=os.path.join(self.repo, "src"), repos=[])
        self.assertFalse(gv._diff_repo_ok(self.repo))
        self.assertEqual(sc.session_changes(SID, NOW)[1]["repos"], [])
        self.assertEqual(sc.changes_index(NOW)[1]["projects"], [])
        self.row = None                                                       # ended: its file-history records only
        self.assertEqual(sc.session_changes(SID, NOW)[0], 404)

    def test_unsure_or_other_sessions_file_not_listed(self):
        self.rec(self.b, NOW - 195, sid=SID2)
        self.recs = [(NOW - 200, NOW - 190, self.a, False), (NOW - 200, NOW - 190, self.b, True), (NOW - 200, NOW - 190, "", False), (0.0, NOW - 90, "", False),
                     (NOW - 200, NOW - 190, os.path.join(self.repo, "build", "tests", "x.py"), True), (NOW - 200, NOW - 190, os.path.join(self.tmp, "tests", "x.py"), True),
                     (NOW - 200, NOW - 190, os.path.join(self.repo, "tests", "README.md"), True), (NOW - 200, NOW - 190, os.path.join(self.other, "tests", "x.py"), True)]
        self.assertEqual(self.listed(), {"src/a.py": [SID], "tests/test_b.py": [SID2]})
        self.recs.append((NOW - 100, NOW - 90, self.b, True))                 # a later change of its own
        self.assertEqual(self.listed(), {"src/a.py": [SID], "tests/test_b.py": sorted([SID, SID2])})

    def test_unread_is_partial(self):
        self.recs, self.partial = None, True
        self.assertEqual(self.listed(), {"src/a.py": [SID]})
        self.assertNotIn("cut", sc.changes_index(NOW)[1])
        # only the session's own entry says so, and a project it cannot have files in is whole
        self.rec(os.path.join(self.repo, "c.py"), NOW - 40, sid=SID2)
        self.rec(os.path.join(self.other, "x.py"), NOW - 50, sid=SID2)
        ix = sc.changes_index(NOW)[1]
        self.assertEqual({(p["proj"], s["sid"], s.get("partial")) for p in ix["projects"] for s in p["sessions"]},
                         {("repo", SID, True), ("repo", SID2, None), ("other", SID2, None)})
        self.assertEqual([sc.project_changes(r, NOW)[1]["partial"] for r in (self.repo, self.other)], [True, False])
        self.assertEqual([sc.session_changes(s, NOW)[1]["partial"] for s in (SID, SID2)], [True, False])
        for p in (os.path.join(self.repo, "c.py"), os.path.join(self.other, "x.py")):
            fh._FH["by_p"].pop(p)
        # an edit history that is still being read cannot tell whose change it was
        self.recs, fh._FH["partial"] = [(NOW - 200, NOW - 190, self.a, True)], True
        self.assertEqual(self.listed(), {"src/a.py": [SID]})
        self.partial = fh._FH["partial"] = False
        self.row["plat"] = "codex"                                            # Claude Code records only
        self.assertEqual(self.listed(), {"src/a.py": [SID]})
        self.row.pop("plat")
        self.assertEqual(self.listed(), {"src/a.py": [SID], "tests/test_a.py": [SID]})


class Groups(Base):
    """Worktrees of one main checkout grouped under it (R1-R3); worktree records belong to ended sessions (recorded roots)."""
    def setUp(self):
        super().setUp()
        self.wt1, self.wt2 = os.path.join(self.tmp, "wt1"), os.path.join(self.tmp, "wt2")
        for d in (self.wt1, self.wt2):
            os.makedirs(os.path.join(d, ".git"))
        roots = (self.repo, self.other, self.wt1, self.wt2)
        groot = lambda d: next((r for r in roots if d == r or d.startswith(r + os.sep)), "")   # noqa: E731
        self._p(fh, "_git_root", groot)
        self._p(gi, "_git_root", groot)
        self.mains = {self.wt1: self.repo, self.wt2: self.repo}
        self._p(sc.git_wt, "main_of", lambda p, tick=None: self.mains.get(p, ""))
        self.rec(os.path.join(self.wt1, "x.py"), NOW - 40, sid=SID2)
        self.rec(os.path.join(self.wt2, "y.py"), NOW - 50, sid=SID3)

    def index(self):
        code, ix = sc.changes_index(NOW)
        self.assertEqual(code, 200)
        return {p["root"]: p for p in ix["projects"]}

    def test_r1_index_groups_worktrees_main_absent(self):
        pj = self.index()
        self.assertEqual(set(pj), {self.wt1, self.wt2})                     # flat list, main has no row of its own
        mk = os.path.realpath(self.repo)
        for p in pj.values():
            self.assertEqual((p["main"], p["mproj"]), (mk, "repo"))
        code, out = sc.project_changes(self.repo, NOW)
        self.assertEqual(code, 200)
        self.assertEqual([r["root"] for r in out["repos"]], [self.wt1, self.wt2])   # newest first, no main entry
        self.assertLessEqual(set(self.git_roots), {self.wt1, self.wt2})            # no git call for the main

    def test_r1_main_with_edits_shares_group_string(self):
        self.mains = {self.wt1: os.path.realpath(self.repo), self.wt2: self.repo}   # two spellings of one main
        self.rec(os.path.join(self.repo, "a.py"), NOW - 10)
        pj = self.index()
        self.assertEqual({p["main"] for p in pj.values()}, {self.repo})
        self.assertEqual(pj[self.repo]["n"], 1)                              # counts unchanged by the group

    def test_r2_project_root_main_multi_repo(self):
        self.rec(os.path.join(self.repo, "a.py"), NOW - 60)
        code, out = sc.project_changes(self.repo, NOW)
        self.assertEqual(code, 200)
        self.assertEqual([r["root"] for r in out["repos"]], [self.repo, self.wt1, self.wt2])   # main first
        sids = {r["root"]: [f["sids"] for f in r["files"]] for r in out["repos"]}
        self.assertEqual(sids, {self.repo: [[SID]], self.wt1: [[SID2]], self.wt2: [[SID3]]})
        self.assertEqual(set(self.git_roots), {self.repo, self.wt1, self.wt2})
        _c, one = sc.project_changes(self.wt1, NOW)                          # a worktree root: its own files only
        self.assertEqual([r["root"] for r in one["repos"]], [self.wt1])

    def test_r3_unresolved_or_gone_or_lone_worktree_ungrouped(self):
        gone = os.path.join(self.tmp, "gone-main")
        for mains in ({self.wt1: None, self.wt2: None}, {self.wt1: gone, self.wt2: gone}, {self.wt1: self.other}):
            self.mains = mains
            pj = self.index()
            self.assertEqual(set(pj), {self.wt1, self.wt2}, mains)
            self.assertFalse([p for p in pj.values() if "main" in p], mains)

    def test_r2_unrelated_main_404(self):
        self.assertEqual(sc.project_changes(self.other, NOW)[0], 404)
        self.assertEqual(sc.project_changes(os.path.join(self.tmp, "nowhere"), NOW)[0], 404)

    def test_r2_group_members_capped_cut(self):
        with mock.patch.object(sc, "OVC_REPO_MAX", 1):
            _c, out = sc.project_changes(self.repo, NOW)
        self.assertEqual([r["root"] for r in out["repos"]], [self.wt1])
        self.assertEqual(out["cut"], 1)                                      # wt2's one file is not listed


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = chouette("demo")
        cls.dh = chouette("demo_http")
        cls.dd = chouette("demo_data")
        a = 1_790_000_000
        cls.w = cls.demo.World(anchor=a, page_build="abc123def456", now=a)

    def test_r1_demo_shape(self):
        sid = self.w.by["web"]["sid"]
        code, out = self.dh.demo_session_changes(self.w, sid)
        self.assertEqual(code, 200)
        self.assertLessEqual(set(out), TOP_KEYS)
        self.assertTrue(out["repos"])
        for r in out["repos"]:
            self.assertLessEqual(set(r), REPO_KEYS)
            for f in r["files"]:
                self.assertEqual(set(f) - {"ign"}, FILE_KEYS)   # `ign` is optional, present only when true
                self.assertIs(f.get("ign", True), True)
        self.assertEqual(self.dh.demo_session_changes(self.w, SID2)[0], 404)
        _c, fl = self.dh.demo_filehist(self.w)
        self.assertIn(sid, fl["last_sid"])
        _c, ix = self.dh.demo_changes_index(self.w)                         # demo counts = demo list rows, as the server
        for p in ix["projects"]:
            _c, pl = self.dh.demo_project_changes(self.w, p["root"])
            self.assertEqual(p["n"], len(pl["repos"][0]["files"]))
            for s in p["sessions"]:
                self.assertEqual(s["n"], sum(len(r["files"]) for r in self.dh.demo_session_changes(self.w, s["sid"])[1]["repos"]))

    def test_r1_demo_groups(self):
        main, wts = self.dd.REPOS["acme-web"]
        _c, ix = self.dh.demo_changes_index(self.w)
        pj = {p["root"]: p for p in ix["projects"]}
        self.assertEqual((pj[main]["main"], pj[wts[0][0]]["main"], pj[main]["mproj"]), (main, main, "acme-web"))
        _c, out = self.dh.demo_project_changes(self.w, main)
        self.assertEqual([r["root"] for r in out["repos"]], [main, wts[0][0]])
        _c, one = self.dh.demo_project_changes(self.w, wts[0][0])
        self.assertEqual([r["root"] for r in one["repos"]], [wts[0][0]])

    def test_r4_demo_diff_one_path(self):
        cwd = self.w.by["web"]["cwd"]
        out = self.w.git_diff(cwd, "src/checkout/Form.tsx")
        self.assertEqual(out["diff"].count("diff --git"), 1)
        self.assertIn("src/checkout/Form.tsx", out["diff"])



class NoCommitYet(unittest.TestCase):
    """Real git in a temp repo without a commit: there is no HEAD to compare with, so every file is new."""

    def setUp(self):
        self.repo = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo, True)
        env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        sc._OVC_CACHE.clear()
        self.addCleanup(sc._OVC_CACHE.clear)
        for rel in ("a.py", "b.py"):
            with open(os.path.join(self.repo, rel), "w", encoding="utf-8") as f:
                f.write("x = 1\n")
        self.git("init", "-q")
        self.git("add", "a.py")

    def git(self, *a):
        return subprocess.run(["git", "-C", self.repo] + list(a), check=True, capture_output=True).stdout.decode("utf-8").strip()

    def entry(self):
        return sc._repo_entry(self.repo, {"a.py": NOW, "b.py": NOW}, 0, NOW)

    def test_files_are_listed_as_new(self):
        ent = self.entry()
        self.assertNotIn("err", ent)
        self.assertEqual([(f["rel"], f["st"], f["add"], f["untr"], f["same"]) for f in ent["files"]],
                         [("a.py", "A", 1, False, False), ("b.py", "A", 1, True, False)])

    def test_broken_head_stays_an_error(self):
        with open(os.path.join(self.repo, ".git", *self.git("symbolic-ref", "HEAD").split("/")), "w", encoding="utf-8") as f:
            f.write("garbage\n")
        ent = self.entry()
        self.assertEqual((ent["files"], ent["err"]), (None, "git failed"))


if __name__ == "__main__":
    unittest.main()
