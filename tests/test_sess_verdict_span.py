"""Test files changed between a failed test run and the pass after it (sess_verdict._span, _changed, _tests): which runs make the
span, which changes are counted, and what only says «or more». Scratch transcripts, a fixed clock, no git process."""
import json
import os
import re
import shutil
import time
import unittest
from unittest import mock

from tests import test_sess_verdict as T
from tests._load import chouette

SV, WR, HE, FH, CL = T.SV, T.WR, T.HE, T.FH, T.CL
SP = chouette("sec_testpaths")
A, B, R, Q, NOW = T.A, T.B, T.R, T.Q, T.NOW
full, log = T.full, T.log
UNSURE = [("shared", {"shared": True}, "x"), ("unavailable", {"unavailable": True}, "x"), ("git", {}, "git checkout x -- tests")]


class Runs(unittest.TestCase):
    """verdicts() with ready records: runs at 1000 s (failed) and 500 s (passed) unless said otherwise."""

    def of(self, rows, *recs, steps=None, commits=(), co=None):
        """(tfiles, tmore, tfrom) of the card; a record = (age of the change, path[, sure[, checkout[, repo]]])."""
        rows = [dict(r, co=R) for r in rows]
        lg = log(A, *(steps or [NOW - r["ts"] + 10 for r in rows]))
        lg["commits"] = [[NOW - c, R] for c in commits]
        full_ = [x + (True, R, R)[len(x) - 2:] for x in recs]
        tests = [(repo, rel, c, NOW - ago, NOW - ago, sure) for ago, rel, sure, c, repo in full_]
        c = T.ask({A: T.ed(5000)}, [lg], rows, tests=tests)[0]
        self.assertIsNone(c["tfiles"] if c["st"] != "pass" else None)
        return c["tfiles"], c["tmore"], c["tfrom"]

    def test_span_open_close_commit(self):   # R1
        red, ok, e = full(1000, 50, 1), full(500, 50), (700, "tests/test_a.py")
        self.assertEqual(self.of([red, ok], e), (1, False, None))
        self.assertEqual(self.of([red], e), (None, False, None))                                          # no pass yet
        self.assertEqual(self.of([full(1000, 50), ok], e), (None, False, None))                           # nothing failed
        self.assertEqual(self.of([red, full(800, 50, 2), ok], (900, "tests/test_a.py")), (1, False, None))   # fail, fail, pass
        # a pass of fewer tests stays open: the next pass takes its place; a pass of all of them does not move
        late = (300, "tests/test_a.py")
        self.assertEqual(self.of([red, full(500, 9)], late), (None, False, 50))
        self.assertEqual(self.of([red, full(500, 9), full(200, 50)], late), (1, False, None))
        self.assertEqual(self.of([red, full(500, 0), full(200, 50)], late), (1, False, None))              # a count that is not recorded
        self.assertEqual(self.of([red, ok, full(200, 50)], e), (1, False, None))
        self.assertEqual(self.of([red, ok, full(200, 50)], late), (None, False, None))
        # tests that were removed: each later pass is as large as the first one, and none of them moves the end
        less = [full(1000, 957, 1), full(500, 956), full(250, 956), full(100, 956)]
        self.assertEqual(self.of(less, late, (150, "tests/test_b.py")), (None, False, 957))
        self.assertEqual(self.of(less, e, late), (1, False, 957))
        self.assertEqual(self.of([full(1000, 10040, 1), full(500, 59), full(200, 10042)], late), (1, False, None))
        self.assertEqual(self.of([full(1000, 957, 1), full(500, 956), full(200, 16)], e, late), (1, False, 957))
        # the largest failed run is the size to reach
        self.assertEqual(self.of([full(1000, 90, 1), full(800, 9, 1), full(500, 9)], e), (1, False, 90))
        # a commit alone keeps it, the next test run after the commit ends it
        self.assertEqual(self.of([red, ok], e, commits=[400]), (1, False, None))
        self.assertEqual(self.of([red, ok, full(200, 50)], e, commits=[400]), (None, False, None))
        self.assertEqual(self.of([red, ok, full(200, 50)], e, commits=[600]), (1, False, None))
        self.assertEqual(self.of([red, ok, T.fast(200)], e, commits=[400]), (1, False, None))              # a gate without tests
        # a new failed run starts over, and a red gate step is no failed test
        self.assertEqual(self.of([red, ok, full(400, 50, 1)], e), (None, False, None))
        self.assertEqual(self.of([red, ok, full(400, 50, 1), full(200, 50)], e), (None, False, None))
        self.assertEqual(self.of([red, ok, full(400, 50, 1), full(200, 50)], e, late), (1, False, None))
        self.assertEqual(self.of([T.fast(1000, rc=1), T.chk(500, arch=(0, 40, 0), tests=(0, 50, 0))], e), (None, False, None))

    def test_span_same_runner(self):   # R2
        P, J = (lambda *a: T.by("pytest", full(*a))), (lambda *a: T.by("jest", full(*a)))
        e, late, red = (900, "tests/test_a.py"), (600, "tests/test_a.py"), P(1000, 50, 1)
        # the pass between is no green run: a change after it still counts, and its size is no size
        self.assertEqual(self.of([red, J(700, 976), P(500, 50)], late), (1, False, None))
        self.assertEqual(self.of([red, J(800, 976, 1), J(700, 976), P(500, 50)], late), (1, False, None))
        # after a smaller repeat the other tool's larger pass does not take its place
        rows = [red, P(800, 9), J(500, 976)]
        self.assertEqual(self.of(rows, late), (None, False, None))
        self.assertEqual(self.of(rows, e), (1, False, None))
        self.assertEqual(self.of([red, P(800, 9), J(500, 5)], e), (1, False, None))        # 5 is no smaller repeat of 50
        self.assertEqual(self.of([red, P(800, 9)], e), (1, False, 50))
        # a new red of the other tool starts its own story
        self.assertEqual(self.of([red, P(800, 50), J(700, 9, 1), J(500, 9)], e, late), (1, False, None))
        # a red without a tool adds its size, but the tool's own full pass is no smaller repeat once any pass reached that size
        both = [J(1000, 100, 1), full(900, 976, 1)]
        self.assertEqual(self.of(both + [P(700, 976), J(500, 100)], late), (1, False, None))
        self.assertEqual(self.of(both + [J(700, 100), P(500, 976)], (800, "tests/test_a.py")), (1, False, None))
        self.assertEqual(self.of(both + [J(500, 100)], late), (1, False, 976))
        self.assertEqual(self.of([full(1000, 976, 1), J(900, 100, 1), P(700, 976), J(500, 100)], late), (1, False, None))
        # no tool on one side: as before; a red without one takes the tool of the next red
        self.assertEqual(self.of([red, full(500, 50)], late), (1, False, None))
        self.assertEqual(self.of([full(1000, 50, 1), J(500, 50)], late), (1, False, None))
        self.assertEqual(self.of([full(1000, 50, 1), P(900, 50, 1), J(700, 976), P(500, 50)], late), (1, False, None))

    def test_fewer_tests(self):   # R2
        for red, ok, want in ((957, 16, 957), (16, 16, None), (16, 957, None), (0, 16, None), (957, 0, None), (0, 0, None)):
            rows = [T.chk(1000, 1, tests=(1, red, 2)), full(500, ok)]
            self.assertEqual(self.of(rows), (None, False, want), (red, ok))
            c = T.ask({A: T.ed(5000)}, [log(A, 1010, 510)], rows)[0]
            self.assertEqual((c["st"], c["n"], c["nf"], c["after"]), ("pass", ok or None, None, 0))   # the verdict itself stays

    def test_time_checkout_and_repo(self):   # R1 R4
        rows, one = [full(1000, 50, 1), full(500, 50)], (700, "tests/test_a.py")
        self.assertEqual(self.of(rows, (1000, "tests/x.py"), (500, "tests/y.py")), (1, True, None))   # y: while the pass was running
        self.assertEqual(self.of(rows, (1005, "tests/x.py"), one), (1, True, None))                     # while the failed run was going
        self.assertEqual(self.of(rows, (1100, "tests/x.py"), (400, "tests/y.py"), one), (1, False, None))
        self.assertEqual(self.of(rows, one, (600, "tests/test_a.py", False), (400, "tests/test_a.py")), (1, False, None))
        self.assertEqual(self.of(rows, (700, "tests/x.py", True, "/w/third")), (None, False, None))
        self.assertEqual(self.of(rows, (700, "tests/x.py", True, Q, Q)), (None, False, None))
        self.assertEqual(self.of(rows, one, (700, "", False, "", "")), (1, True, None))
        self.assertEqual(self.of(rows, (700, "", False, "", "")), (None, False, None))

    def test_change_after_the_pass(self):   # R4
        """`after` of the card and of a run that ended at 500 s, from records alone: files a script changed are in no edit list."""
        def got(*recs, rows=(full(1000, 50, secs=100),), steps=(1100,), edits=T.ed(5000), run=(1300, 500, R)):
            tests = [(r, rel, R, NOW - a if a else 0.0, NOW - b, sure) for a, b, rel, sure, r in [x + (True, R)[len(x) - 3:] for x in recs]]
            c, g = T.ask({A: edits}, [log(A, *steps)], rows, runs=[run], n=True, tests=tests)
            return c["after"], g[0][1]
        t = "tests/test_a.py"
        self.assertEqual(got(), (0, 0))
        self.assertEqual(got((300, 295, t)), (1, 1))
        self.assertEqual(got((700, 695, t)), (1, 0))                               # after the test, before the end of the run
        self.assertEqual(got((300, 295, t), (200, 195, t), (200, 195, "tests/b.py")), (2, 2))
        self.assertEqual(got((300, 295, t), edits={(R, t): NOW - 250, (R, "src/a.py"): NOW - 250}), (2, 2))   # one count per path
        # not sure: whose change, which file, or when it began. A known count stays
        for rec in ((300, 295, t, False), (300, 295, "", False, ""), (0, 295, t, False), (1050, 295, t), (300, 295, "", False, R)):
            self.assertEqual(got(rec), (None, None), rec)
            self.assertEqual(got(rec, (200, 195, "tests/b.py")), (1, 1), rec)
        self.assertEqual(got((0, 1000, t, False))[0], None)                        # ended with the test, begun nobody knows when
        self.assertEqual(got((300, 295, t, True, Q)), (0, 0))
        self.assertEqual(got((300, 295, t, True, Q), run=(1300, 500, Q)), (0, None))   # the run's own repo is not the card's
        self.assertEqual(got((300, 295, t, True, Q), run=(1300, 500, "")), (0, None))
        # the test command itself: snapshots it wrote, also in a repeat that has no step of its own; what ran before it is no change
        for rec in ((1100, 1000, "tests/s.snap"), (1100, 999, "tests/s.snap", False), (1200, 1150, t), (1200, 1150, "", False, "")):
            self.assertEqual(got(rec), (0, 0), rec)
        twice = (full(1090, 50, 1, secs=10), full(1040, 50, secs=10))
        self.assertEqual(got((1049, 1040, "tests/s.snap"), rows=twice)[0], None)
        self.assertEqual(got((1050, 1040, "tests/s.snap"), rows=twice)[0], 0)
        self.assertEqual(got((1100, 900, t)), (None, 0))                           # the command went on after the test

    def test_names(self):   # R1
        yes = ["tests/fixtures/a.csv", "src/FooTest.java","src/FooTests.cs", "src/FooSpec.scala", "src/FooIT.java", "src/foo_spec.rb", "a/foo_test.go", "a/b.test.ts", "a/b.spec.ts",
               "test_a.py"] + [d + "/x.py" for d in SP.DIRS]
        no = ["src/latest.py", "src/contest.py", "src/AUDIT.py", "docs/tests/a.py", "tests/README.md", ".git/tests/x", "src/a.py"]
        self.assertEqual(([x for x in yes if not SV.is_test(x)], [x for x in no if SV.is_test(x)]), ([], []))
        self.assertEqual([x for x in yes if not WR.maybe_test("/w/app/" + x)], [])
        self.assertFalse(WR.maybe_test("/w/app/src/a.py"))


class Live(unittest.TestCase):
    """The whole way: transcript lines and edit records -> the reply. Failed at 2000 s with 90 tests, passed at 1000 s with 90."""
    bash, sub, touch = T.Bash.bash, T.Bash.sub, T.Bash.touch

    def setUp(self):
        T.Bash.setUp(self)
        self.files = {os.path.join(self.repo, "src", "a.py"): NOW - 5000}
        self.rows = [dict(full(ago, 90, nf), v=1, repo=self.repo) for ago, nf in ((2000, 1), (1000, 0))]
        self.evidence()
        m = mock.patch.object(CL, "work_log", lambda: (True, [log(A, 2010, 1010)]))
        m.start()
        self.addCleanup(m.stop)
        self.mt, self.k = NOW, 0

    def evidence(self):
        with open(HE.EV_FILE, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in self.rows)

    def diff(self, *rels, ago=1500, secs=5, cmd="python3 fix.py", fp=None, root=None, **kw):
        """A Bash call that ended with a diff of these files."""
        self.k += 1
        self.mt += 1
        ps, fp = [os.path.join(root or self.repo, r) for r in rels], fp or self.fp
        d = dict({"files": [{"filePath": p, "hunks": [{"lines": ["+secrettext"]}]} for p in ps[:5]], "changedFiles": ps, "moreFiles": max(0, len(ps) - 5)}, **kw)
        self.bash((ago, cmd), fp=fp, mt=self.mt, message={"usage": {}, "content": [
            {"type": "tool_use", "id": "t%d" % self.k, "name": "Bash", "input": {"command": cmd}}]})
        with open(fp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - ago + secs)), "message": {
                "content": [{"type": "tool_result", "tool_use_id": "t%d" % self.k}]}, "toolUseResult": {"bashEditDiff": d}}) + "\n")
        os.utime(fp, (self.mt, self.mt))

    def edit(self, rel, ago, sid=A, root=None):
        self.times.setdefault(os.path.join(root or self.repo, rel), []).append((NOW - ago, sid))

    def got(self):
        for m in (WR._WR_SUBS, WR._WR_OUT):
            m.clear()
        SV._SV.update(at=0.0, v=None)
        row = SV.session_verdict()[1]["rows"][A]
        self.assertEqual((row["st"], row["n"]), ("pass", 90))
        return row["tfiles"], row["tmore"]

    def reset(self):
        self.times.clear()
        WR._WR_FILE.clear()
        if os.path.exists(self.fp):
            os.unlink(self.fp)
        shutil.rmtree(self.fp[:-6], True)
        self.bash()

    def test_edit_between_fail_and_pass(self):   # R1
        for how in (lambda ago: self.edit("tests/test_a.py", ago), lambda ago: self.bash((ago, "echo 1 > tests/test_a.py")), lambda ago: self.diff("tests/test_a.py", "src/a.py", ago=ago)):
            for ages, want in (((1500,), (1, False)), ((1500, 300), (1, False)), ((2500,), (None, False)), ((300,), (None, False)), ((1010,), (1, False))):
                self.reset()
                for ago in ages:
                    how(ago)
                self.assertEqual(self.got(), want, ages)
        # all three ways: the same file counts once; a removed test file is a changed one
        self.reset()
        self.edit("tests/test_a.py", 1600)
        self.diff("tests/test_a.py", "tests/test_b.py")
        self.bash((1400, "rm tests/test_c.py; echo 1 > src/a.py"), mt=NOW + 50)
        self.assertEqual(self.got(), (3, False))

    def test_script_change_after_the_pass_is_no_zero(self):   # R4
        def after():
            self.got()
            return SV._SV["v"]["rows"][A]["after"]
        for change, want in ((lambda: None, 0), (lambda: self.diff("tests/test_a.py", ago=300), 1), (lambda: self.diff("tests/test_a.py", ago=300, shared=True), None),
                             (lambda: self.diff("tests/s.snap", ago=1010, secs=11, cmd="npm test"), 0), (lambda: self.diff("tests/README.md", "src/a.py", ago=300), 0)):
            self.reset()
            change()
            self.assertEqual(after(), want)
        with mock.patch.object(WR, "session_tests", lambda *a: None):   # not read
            self.assertIsNone(after())

    def test_worktree_subagent_and_names(self):   # R1
        self.reset()
        wt = os.path.join(self.repo, ".claude", "worktrees", "w1")
        self.rows[0]["repo"] = wt
        self.evidence()
        self.edit("tests/test_a.py", 1600)
        self.edit("tests/test_a.py", 1500, root=wt)
        self.assertEqual(self.got(), (1, False))
        self.diff("src/FooTest.java", "spec/foo_spec.rb", "docs/tests/a.py", fp=self.sub())
        self.assertEqual(self.got(), (3, False))
        self.reset()
        self.edit("tests/test_a.py", 1500, root=os.path.join(self.repo, ".claude", "worktrees", "w2"))
        self.assertEqual(self.got(), (None, False))

    def test_unsure_is_or_more_never_zero(self):   # R4
        cases = [(n, lambda rel, kw=kw, cmd=cmd: self.diff(rel, cmd=cmd, **kw)) for n, kw, cmd in UNSURE] + [
            ("ends after the pass", lambda rel: self.diff(rel, secs=1200)),
            ("cut", lambda _r: self.diff("src/a.py", moreFiles=3)),
            ("other session", lambda rel: (self.edit(rel, 1497, sid=B), self.diff(rel))),
            ("no result", lambda _r: self.bash((1500, "sed -i s/a/b/ src/*.py"))),
            ("folder", lambda _r: self.bash((1500, "rm -r tests"))),
            ("gone", lambda _r: self.diff("tests/x.py", root="/nowhere/app-wt"))]
        for name, change in cases:
            self.reset()
            change("tests/test_b.py")
            self.assertEqual(self.got(), (None, False), name)
            self.edit("tests/test_a.py", 1500)
            self.assertEqual(self.got(), (1, True), name)
        with mock.patch.object(WR, "session_tests", lambda *a: None):   # not read
            self.assertEqual(self.got(), (1, True))

    def test_other_session_edit_not_counted(self):   # R4
        self.reset()
        self.edit("tests/test_b.py", 1500, sid=B)
        self.assertEqual(self.got(), (None, False))
        self.diff("tests/test_b.py", ago=1501, secs=3)
        self.assertEqual(self.got(), (None, False))
        self.diff("tests/test_b.py", ago=1300)   # a later change of its own
        self.assertEqual(self.got(), (1, False))

    def test_ignored_and_outside_files_say_nothing(self):   # R1
        self.reset()
        self.diff("build/tests/x.py", "tests/README.md", shared=True)
        self.diff("tests/x.py", root=self.tmp)
        self.edit("tests/test_a.py", 1500)
        self.assertEqual(self.got(), (1, False))

    def test_old_subagent_file_is_read(self):   # R4
        """The failed run is older than the subagent files read by default."""
        day = WR.WR_KEEP_S
        self.reset()
        self.rows[0]["ts"] = NOW - 2 * day
        self.evidence()
        self.diff("tests/test_a.py", ago=day + 500, fp=self.sub("agent-old"))
        os.utime(self.sub("agent-old"), (NOW - day - 400,) * 2)
        with mock.patch.object(CL, "work_log", lambda: (True, [log(A, 2 * day + 10, 1010)])):
            self.assertEqual(self.got(), (1, False))

    def test_failed_run_older_than_the_change_records(self):   # R4
        day = 86400
        for red, ages, want in ((7.5, (7.1, 5), (1, True)), (7.5, (6.9, 5), (2, True)), (7.5, (7.1,), (None, False)), (6.95, (6.9, 5), (2, False))):
            self.reset()
            self.rows = [dict(r, ts=NOW - int(d * day)) for r, d in zip(self.rows, (red, 4))]
            self.evidence()
            self.bash(*[(int(d * day), "echo 1 > tests/test_%s.py" % "ab"[i]) for i, d in enumerate(ages)])
            with mock.patch.object(CL, "work_log", lambda: (True, [log(A, int(red * day) + 10, 4 * day + 10)])):
                self.assertEqual(self.got(), want, (red, ages))

    def test_no_content_no_path_nothing_on_disk(self):   # R5
        self.reset()
        self.diff("tests/test_secretname.py", "src/a.py")
        before = sorted(os.path.join(d, x) for d, ds, fs in os.walk(self.tmp) for x in ds + fs)
        self.assertEqual(self.got(), (1, False))
        self.assertIsNone(re.search(r"secret|\.py|/|\+", json.dumps(SV._SV["v"])))
        self.assertNotIn("secrettext", repr(list(WR._WR_FILE.values())))
        self.assertEqual(sorted(os.path.join(d, x) for d, ds, fs in os.walk(self.tmp) for x in ds + fs), before)


if __name__ == "__main__":
    unittest.main()
