"""Newest test result per session and the gate word of a finished pipeline run (chouette/sess_verdict.py). Synthetic rows, a fixed
clock and temp folders only."""
import json
import ntpath
import os
import re
import shutil
import subprocess
import tempfile
import time
import types
import unittest
from unittest import mock

from tests._load import ROOT, chouette

SV = chouette("sess_verdict")
CL = chouette("commit_link")
FH = chouette("file_hist")
HE = chouette("harness_evidence")
SS = chouette("sessions")
LP = chouette("live_probe")
WR = chouette("write_repos")
WS = chouette("write_shell")
GI = chouette("gitinfo")
MEMO = chouette("memo")
RG = chouette("routes_git")
NOW = 2_000_000_000
A, B, C = "aaaaaaaa-1", "bbbbbbbb-2", "cccccccc-3"
R, Q = "/w/app", "/w/other"
FILES = ("src/a.py", "src/b.py", "tests/test_a.py")
NO_SPAN = {"tfiles": None, "tmore": False, "tfrom": None}


def chk(ago, rc=0, mode="full", secs=10, **steps):
    """`check` row that ended `ago` s before NOW; steps = name=(rc, n, failed); `secs` = its whole duration."""
    st = [{"name": k.replace("_", "-"), "rc": v[0], "n": v[1], "failed": v[2], "secs": 0} for k, v in steps.items()]
    (st or [{}])[0]["secs"] = secs
    return {"kind": "check", "ts": NOW - ago, "mode": mode, "rc": rc, "steps": st}


def full(ago, n=100, failed=0, **kw):
    rc = 1 if failed else 0
    return chk(ago, rc, tests=(rc, n, failed), **kw)


def fast(ago, rc=0, **kw):
    return chk(ago, rc, "fast", arch=(rc, 40, rc), **kw)


def run(ago, res="pass", n=30, failed=0, secs=None, mode="hook-test"):
    if res == "unknown":
        n = failed = None
    return {"kind": "run", "ts": NOW - ago, "mode": mode, "res": res, "steps": [{"name": "test", "n": n, "failed": failed, "secs": secs}]}


def by(tool, row):
    """The row with the test tool on each of its steps, as hooks/ev_hook.py writes it on a test step."""
    return dict(row, steps=[dict(s, runner=tool) for s in row["steps"]])


def zero(row):
    """The row with the mark «no test ran» on its first step (hooks/ev_hook.py writes it)."""
    return dict(row, steps=[dict(row["steps"][0], zero=True)] + row["steps"][1:])


def log(sid, *steps, commits=()):
    """work_log() row; a step is an age in seconds (a test) or (age, code)."""
    st = sorted([NOW - x, "t"] if isinstance(x, int) else [NOW - x[0], x[1]] for x in steps)
    return {"sid": sid, "commits": [[NOW - 9000, r] for r in commits], "steps": st}


def ed(*ages, repo=R):
    return {(repo, f): NOW - a for f, a in zip(FILES, ages)}


def ask(edits, logs, rows=(), runs=(), sids=(A,), floor=0, repos=(), unread=(), n=False, **of_a):
    """(card of A, [gate word of each run, with `n` (word, edits)]); a run = (t0 age, end age[, repo]); of_a = co, blind."""
    rs = [(i, NOW - r[0], NOW - r[1], r[2] if len(r) > 2 else R) for i, r in enumerate(runs)]
    sess = {s: {"repos": set(repos), "runs": rs if s == A else [], "unread": s in unread} for s in sids}
    sess[A].update(of_a)
    cards, gates = SV.verdicts(edits, logs, {R: (list(rows), floor)}, sess, NOW)
    return cards.get(A), [(w, k) if n else w for _rid, w, k in gates.get(A, ())]


def card(edits, logs, rows=(), **kw):
    c = ask({A: edits}, logs, rows, **kw)[0]
    return c and (c["st"], c["n"], c["nf"], c["after"])


class Card(unittest.TestCase):
    def test_pass_and_files_after(self):   # R1
        c = ask({A: ed(900, 400, 300)}, [log(A, 700)], [full(490, 214, secs=210)])[0]
        self.assertEqual(c, {"st": "pass", "n": 214, "nf": None, "at": NOW - 490, "after": 2, **NO_SPAN})
        # an edit while the run was going counts: the run did not surely see it
        self.assertEqual(card(ed(900, 600), [log(A, 700)], [full(490, 214, secs=210)]), ("pass", 214, None, 1))
        self.assertEqual(card(ed(900, 800), [log(A, 700)], [full(490, 214, secs=210)]), ("pass", 214, None, 0))
        self.assertEqual(card(ed(900, 520), [log(A, 550)], [run(500, secs=50)]), ("pass", 30, 0, 1))

    def test_fail_counts_and_gate_does_not_hide_it(self):   # R1
        e, red = ed(9000), full(800, 354, 1)
        self.assertEqual(card(e, [log(A, 810)], [red]), ("fail", 354, 1, 0))
        self.assertEqual(card(e, [log(A, 810, 410)], [red, fast(400)]), ("fail", 354, 1, 0))
        self.assertEqual(card(e, [log(A, 810, 410)], [red, full(400, 354)]), ("pass", 354, None, 0))
        self.assertEqual(card(e, [log(A, 810, 410)], [full(800), fast(400)]), ("pass", 100, None, 0))
        self.assertEqual(card(e, [log(A, 810, 410)], [full(800), fast(400, rc=1)]), ("gfail", None, None, 0))
        self.assertEqual(card(e, [log(A, 410)], [fast(400)]), ("gate", None, None, 0))
        self.assertEqual(card(e, [log(A, 810)], [run(800, "fail", 55, 3)]), ("fail", 55, 3, 0))
        # check.sh fails before its tests, or in the tests of the second python
        self.assertEqual(card(e, [log(A, 810)], [chk(800, 1, page=(0, 1, 0), screen=(1, 8, 2))]), ("gfail", None, None, 0))
        self.assertEqual(card(e, [log(A, 810)], [chk(800, 1, tests=(0, 100, 0), tests_new=(1, 100, 4))]), ("fail", 100, 4, 0))

    def test_gate_pass_clears_only_the_step_it_ran(self):   # R1
        screen, arch = chk(800, 1, arch=(0, 40, 0), screen=(1, 8, 2)), fast(800, rc=1)
        self.assertEqual(card(ed(9000), [log(A, 810, 410)], [screen, fast(400)])[0], "gfail")
        self.assertEqual(card(ed(9000), [log(A, 810, 410)], [arch, fast(400)])[0], "gate")

    def test_test_pass_does_not_clear_a_red_gate_step(self):   # R1
        e, screen = ed(9000), chk(800, 1, arch=(0, 40, 0), screen=(1, 8, 2))
        two, three = [log(A, 810, 610)], [log(A, 810, 610, 410)]
        self.assertEqual(card(e, two, [screen, run(600)])[0], "gfail")
        self.assertEqual(card(e, two, [screen, full(600)])[0], "gfail")
        self.assertEqual(card(e, two, [screen, chk(600, tests=(0, 100, 0), screen=(0, 8, 0))]), ("pass", 100, None, 0))
        self.assertEqual(card(e, three, [screen, chk(600, screen=(0, 8, 0)), full(400)])[0], "pass")
        # a red test stays under a later red step, whose own pass does not clear it
        self.assertEqual(card(e, three, [full(800, 354, 1), fast(600, rc=1), fast(400)]), ("fail", 354, 1, 0))
        self.assertEqual(card(e, two, [full(800, 354, 1), fast(600, rc=1)]), ("fail", 354, 1, 0))
        # one step has two names: the hook writes «test», check.sh «tests»; «tests-new» is another python
        self.assertEqual(card(e, two, [run(800, "fail", 9, 1), full(600, 9)])[0], "pass")
        self.assertEqual(card(e, two, [full(800, 9, 1), run(600, n=9)])[0], "pass")
        new = chk(800, 1, tests=(0, 100, 0), tests_new=(1, 100, 4))
        self.assertEqual(card(e, two, [new, run(600, n=100)])[0], "fail")
        self.assertEqual(card(e, two, [new, chk(600, tests=(0, 100, 0), tests_new=(0, 0, 0))])[0], "fail")   # no second python: skipped
        self.assertEqual(card(e, three, [screen, run(600), chk(400, screen=(0, 8, 0))])[0], "pass")   # nothing is left open
        self.assertEqual(card(e, three, [screen, run(600, "unknown"), run(400)])[0], "gfail")
        # a red row that names no red step, one that has a step twice, and a row that says 0 over a red step
        self.assertEqual(card(e, two, [chk(800, 1), run(600)])[0], "gfail")
        self.assertEqual(card(e, two, [chk(800, 1), chk(600)])[0], "gate")
        self.assertEqual(card(e, two, [dict(run(800, "fail"), steps=[]), full(600)])[0], "fail")
        twice = chk(600, 1, arch=(0, 40, 0))
        twice["steps"].append(dict(twice["steps"][0], rc=1))
        self.assertEqual(card(e, three, [fast(800, rc=1), twice, full(400)])[0], "gfail")
        self.assertEqual(card(e, [log(A, 810)], [chk(800, 0, screen=(1, 8, 2))])[0], "gfail")

    def test_related_tests_of_the_fast_gate_clear_a_red_run(self):   # R1
        """check.sh --fast runs the tests that name a changed file as step «related»: a test run, but no size of the whole suite."""
        e, two = ed(9000), [log(A, 810, 610)]
        rel = lambda ago, n, rc=0: chk(ago, rc, "fast", arch=(0, 40, 0), related=(rc, n, rc))   # noqa: E731
        gate = lambda *rows: ask({A: e}, two, rows, runs=[(1300, 300)])[1]   # noqa: E731
        small = by("unittest", run(800, "fail", 44, 1))
        self.assertEqual(card(e, two, [small, rel(600, 2325)]), ("pass", 2325, None, 0))
        self.assertEqual(gate(small, rel(600, 2325)), ["ok"])
        # «skipped (no test names a changed file)» is rc 0 without a count: it proves nothing, for a red `related` neither
        self.assertEqual(card(e, two, [small, rel(600, 0)]), ("fail", 44, 1, 0))
        self.assertEqual(gate(small, rel(600, 0)), ["ng"])
        self.assertEqual(gate(rel(800, 44, 1), rel(600, 0)), ["ng"])
        self.assertEqual(card(e, two, [full(800), rel(600, 0)]), ("pass", 100, None, 0))
        # fewer tests than the red run had: not made good
        self.assertEqual(gate(full(800, 10492, 1), rel(600, 224)), ["unk"])
        self.assertEqual(ask({A: e}, two, [full(800, 10492, 1), rel(600, 224)])[0]["tfrom"], 10492)
        # the whole suite clears a red `related`, whose failed count check.sh does not read (it writes 1)
        self.assertEqual(card(e, two, [rel(800, 2325, 1)]), ("fail", 2325, None, 0))
        self.assertEqual(gate(rel(800, 224, 1), full(600, 10492)), ["ok"])

    def test_red_of_another_runner_stays(self):   # R2
        e, two, three = ed(9000), [log(A, 810, 610)], [log(A, 810, 610, 410)]
        red = by("pytest", run(800, "fail", 55, 3))
        for other in (by("jest", run(600, n=976)), by("jest", chk(600, test=(0, 976, 0), mode="hook-test"))):
            self.assertEqual(card(e, two, [red, other]), ("fail", 55, 3, 0))
            self.assertEqual(card(e, three, [red, other, by("pytest", run(400, n=55))])[:2], ("pass", 55))
        self.assertEqual(card(e, three, [red, by("jest", run(600, "fail", 976, 1)), by("jest", run(400, n=976))])[0], "fail")
        whole = dict(red, steps=[])   # a red row without a step names no tool
        self.assertEqual(card(e, two, [whole, by("jest", run(600))])[0], "pass")
        odd = by("pytest", chk(800, 1, "hook-test", test=(0, 9, 0)))   # the exit code is red, its test step is not
        self.assertEqual([card(e, two, [odd, by(w, chk(600, 0, "hook-test", test=(0, 9, 0)))])[0] for w in ("jest", "pytest")], ["gfail", "pass"])
        # a gate step has no tool: any later pass of that step clears it
        lint = by("pytest", chk(800, 1, test=(0, 9, 0), lint=(1, 0, 0)))
        self.assertEqual(card(e, two, [lint, by("jest", chk(600, test=(0, 9, 0), lint=(0, 0, 0)))])[0], "pass")
        # the pipeline run's gate word: a red of one tool, or its smaller repeat, is not made good by the other
        gate = lambda *rows: ask({A: e}, three, rows, runs=[(1300, 300)])[1]   # noqa: E731
        self.assertEqual(gate(red, by("jest", run(600, n=976))), ["ng"])
        self.assertEqual(gate(red, by("pytest", run(600, n=3)), by("jest", run(400, n=976))), ["unk"])
        self.assertEqual(gate(red, by("jest", run(600, n=976)), by("pytest", run(400, n=55))), ["ok"])

    def test_unknown_runner_as_before(self):   # R3
        e, two = ed(9000), [log(A, 810, 610)]
        self.assertEqual(card(e, two, [by("jest", run(800, "fail", 55, 3)), full(600, 100)]), ("pass", 100, None, 0))
        self.assertEqual(card(e, two, [full(800, 55, 3), by("jest", run(600, n=55))])[0], "pass")
        gate = lambda *rows: ask({A: e}, [log(A, 810, 710, 610)], rows, runs=[(1300, 300)])[1]   # noqa: E731
        self.assertEqual(gate(by("jest", run(800, "fail", 55, 3)), full(600, 55)), ["ok"])
        # a red without a tool and without a count, then one with both: a pass as large as the known size makes both good
        self.assertEqual(gate(chk(800, 1, tests=(1, 0, 0)), by("jest", run(700, "fail", 55, 3)), by("jest", run(600, n=55))), ["ok"])

    def test_no_test_ran_is_not_a_pass(self):   # R2
        self.assertEqual(card(ed(9000), [log(A, 810)], [run(800, n=0)])[0], "unk")
        # a check row says it with a mark: a zero without one is a count that was not recorded
        e, two, red = ed(9000), [log(A, 810, 610)], chk(800, 1, "hook-test", test=(1, 10, 2))
        ok = chk(600, 0, "hook-test", test=(0, 0, 0))
        self.assertEqual(card(e, two, [red, ok]), ("pass", None, None, 0))
        self.assertEqual(card(e, two, [red, zero(ok)]), ("unk", None, None, 0))
        self.assertEqual(card(e, two, [zero(ok)], runs=[(700, 500)]), ("unk", None, None, 0))
        self.assertEqual(ask({A: e}, two, [red, zero(ok)], runs=[(900, 500)])[1], ["unk"])
        self.assertEqual(card(e, two, [red, zero(dict(ok, rc=None))])[0], "unk")
        # it closes no red step: a later pass of another step leaves that one open, its own pass does not
        three, screen = [log(A, 810, 610, 410)], chk(800, 1, screen=(1, 8, 2))
        self.assertEqual(card(e, three, [screen, zero(chk(600, screen=(0, 0, 0))), full(400)])[0], "gfail")
        self.assertEqual(card(e, three, [red, zero(ok), full(400, 10)])[0], "pass")
        self.assertEqual(card(e, three, [red, zero(ok), fast(400)])[0], "unk")
        # a red row stays red, and its zero step passed nothing
        self.assertEqual(card(e, [log(A, 810)], [zero(chk(800, 1, test=(0, 0, 0)))])[0], "gfail")
        self.assertEqual(card(e, two, [red, zero(chk(600, 1, tests=(0, 0, 0), arch=(1, 1, 1)))])[:3], ("fail", 10, 2))

    def test_exit_0_with_failed_tests_is_not_a_pass(self):   # R3: a runner told to ignore failures
        e, two, red = ed(9000), [log(A, 810, 610)], chk(800, 1, "hook-test", test=(1, 10, 2))
        odd = chk(600, 0, "hook-test", test=(0, 12, 1))
        self.assertEqual(card(e, two, [odd]), ("unk", None, None, 0))
        self.assertEqual(card(e, two, [red, odd]), ("unk", None, None, 0))
        self.assertEqual(ask({A: e}, two, [red, odd], runs=[(900, 500)])[1], ["unk"])
        three, bare = [log(A, 810, 610, 410)], chk(600, 0, "hook-test", test=(0, 0, 0))
        bare["steps"][0]["res"] = "fail"   # the count is not known
        self.assertEqual(card(e, two, [red, bare]), ("unk", None, None, 0))
        for x in (odd, bare):
            self.assertEqual(card(e, three, [red, x, fast(400)])[0], "unk")   # it did not clear the red step
        self.assertEqual(card(e, two, [red, chk(600, 1, tests=(0, 12, 1), arch=(1, 1, 1))])[:3], ("fail", 10, 2))
        self.assertEqual(card(e, two, [chk(600, 0, tests=(0, 12, 0), perf=(0, 9, 3))])[0], "pass")   # another step's count says nothing about tests

    def test_gradle_pass_without_count(self):   # R1: read from the build line
        e, two = ed(9000), [log(A, 810, 610)]
        self.assertEqual(card(e, two, [run(600, n=None, failed=None)]), ("pass", None, None, 0))
        row = ask({A: e}, two, [run(800, "fail", 231, 2), run(600, n=None, failed=None)])[0]
        self.assertEqual((row["st"], row["n"], row["tfrom"]), ("pass", None, None))

    def test_count_starts_at_the_step(self):   # R1
        """Without a duration the row's end is all it gives; with one, the time between the steps of a gate is missing."""
        self.assertEqual(card(ed(900, 600), [log(A, 700)], [run(500)]), ("pass", 30, 0, 1))
        self.assertEqual(card(ed(900, 695), [log(A, 700)], [full(490, 214, secs=200)])[3], 1)
        # a repeat within CL_WK_GAP has no step of its own: its start counts
        rows = [run(695, "fail", 9, 1, secs=1), run(655, n=9, secs=5)]
        self.assertEqual(card(ed(900, 680), [log(A, 700)], rows), ("pass", 9, 0, 0))

    def test_edit_in_another_checkout_is_not_covered(self):   # R1
        e, row, a, b = ed(900, 800), dict(full(490, secs=210), co=R), (R, FILES[0]), (R, FILES[1])
        for co, want in (({a: R, b: R}, 0), ({a: R, b: "/w/wt"}, None), ({a: "/w/wt", b: "/w/wt"}, None)):
            self.assertEqual(card(e, [log(A, 700)], [row], co=co)[3], want)
        self.assertEqual(card(ed(900, 300), [log(A, 700)], [row], co={a: R, b: "/w/wt"})[3], 1)   # a known count stays
        self.assertEqual(card(e, [log(A, 700)], co={a: R, b: "/w/wt"}), ("unk", None, None, None))   # a lost run: its checkout is not known
        self.assertEqual(card(e, [log(A, 700)], co={a: "/w/wt", b: "/w/wt"}), ("unk", None, None, 0))

    def test_unnamed_write_makes_zero_unknown(self):   # R1
        rows, e = [full(490, secs=210)], ed(900)
        for blind, want in (({R: NOW - 300}, None), ({"": NOW - 300}, None), ({R: NOW - 800}, 0), ({R: NOW - 700}, 0), ({Q: NOW - 300}, 0)):
            self.assertEqual(card(e, [log(A, 700)], rows, blind=blind)[3], want, blind)
        self.assertEqual(card(ed(900, 400), [log(A, 700)], rows, blind={R: NOW - 300})[3], 1)

    def test_count_not_recorded_is_null(self):   # R1
        for row, want in ((full(800, 0), ("pass", None, None, 0)), (chk(800, 1, tests=(1, 0, 1)), ("fail", None, None, 0)),
                          (chk(800, 1, tests=(1, 90, 1)), ("fail", 90, 1, 0)), (run(800, "unknown"), ("unk", None, None, 0)),
                          (dict(full(800), rc=None), ("unk", None, None, 0))):
            self.assertEqual(card(ed(9000), [log(A, 810)], [row]), want)

    def test_none_unknown_and_running(self):   # R2
        e = ed(3000)
        self.assertEqual(ask({A: e}, [log(A, (500, "v"), (400, "b"))])[0],
                         {"st": "none", "n": None, "nf": None, "at": None, "after": None, **NO_SPAN})
        self.assertEqual(card(e, []), ("none", None, None, None))   # not in a ready log = no step
        c = ask({A: ed(3000, 100)}, [log(A, 2000)])[0]
        self.assertEqual((c["st"], c["at"], c["after"]), ("unk", NOW - 2000, 1))
        self.assertEqual(ask({A: e}, [log(A, 700)], [run(600, "unknown")])[0]["at"], NOW - 700)   # its start, as for a lost one
        # a run still going keeps the last result for 15 min; the first run ever has none to keep
        old = full(2000, 100)
        self.assertEqual(card(e, [log(A, 2010, 900)], [old])[0], "pass")
        self.assertEqual(card(e, [log(A, 2010, 901)], [old])[0], "unk")
        self.assertEqual(card(e, [log(A, 60)])[0], "unk")
        # an older lost run is not hidden by one that is going now, nor by a later gate without tests
        self.assertEqual(ask({A: e}, [log(A, 2010, 1800, 1500, 60)], [old])[0]["at"], NOW - 1500)
        self.assertEqual(card(e, [log(A, 2010, 1500, 1300)], [full(2000, 9, 2), fast(1290)])[0], "unk")

    def test_overlapping_runs_of_one_session(self):   # R1 R2
        long_, short = full(500, 900, secs=1500), run(1890, n=12, secs=10)
        both = log(A, 2000, 1900)
        self.assertEqual(card(ed(3000, 1800), [both], [long_, short]), ("pass", 900, None, 1))
        # the step of the short run, taken while the gate ran, has its own row: it is not a lost run
        self.assertEqual(card(ed(3000), [both], [short, long_])[0], "pass")
        self.assertEqual(card(ed(3000), [both], [long_])[0], "unk")

    def test_docs_only_and_no_edits_have_no_row(self):   # R2
        docs = {(R, f): NOW - 100 for f in ("docs/app.js", "README", "notes.md", "a/b.TXT", "logo.svg", "CHANGELOG")}
        self.assertIsNone(card(docs, [log(A, 200)], [full(190)]))
        self.assertIsNone(card({}, [log(A, 200)], [full(190)]))
        self.assertEqual(card({**docs, **ed(300)}, [log(A, 200)], [full(190)]), ("pass", 100, None, 0))
        for f in ("tests/test_a.py", "requirements-dev.txt", "CMakeLists.txt", "conf.json", "src/docs/a.js", "license_check.py"):
            self.assertTrue(SV.is_code(f), f)
        # data under a test folder changes a result; a README there does not
        for f in ("tests/fixtures/a.csv", "pkg/mocks/deep/b.TXT", "/nowhere/app-wt/tests/a.csv"):
            self.assertTrue(SV.is_code(f), f)
        for f in ("tests/README.md", "tests/README.txt", "tests/a.log", "docs/tests/a.csv", "data/a.csv", "tests.csv"):
            self.assertFalse(SV.is_code(f), f)
        self.assertEqual(card({**ed(900), (R, "tests/fixtures/a.csv"): NOW - 100}, [log(A, 200)], [full(190)])[3], 1)

    def test_card_is_about_the_repo_of_the_newest_edit(self):   # R1
        e = {**ed(3000), **ed(100, repo=Q)}
        self.assertEqual(card(e, [log(A, 200)], [full(190)])[0], "unk")   # its step has no row in that repo
        self.assertEqual(card({**ed(40), **ed(3000, 50, repo=Q)}, [], [])[0], "none")


class Owner(unittest.TestCase):
    def test_two_sessions_own_nothing(self):   # R4
        two = {A: ed(3000), B: ed(3000)}
        logs, row = [log(A, 2010), log(B, 2100)], [full(2000)]
        got = SV.verdicts(two, logs, {R: (row, 0)}, {s: {"repos": set(), "runs": []} for s in (A, B)}, NOW)[0]
        self.assertEqual([got[s]["st"] for s in (A, B)], ["unk", "unk"])
        # not linked to the repo: does not compete, and never owns the row
        self.assertEqual(ask({A: ed(3000)}, logs, row)[0]["st"], "pass")
        self.assertEqual(ask({A: ed(3000, repo=Q)}, [log(A, 2010)], row)[0]["st"], "unk")
        # linked by a commit, or by the folder it was started in
        self.assertEqual(ask({A: ed(3000)}, [log(A, 2010), log(B, 2100, commits=[R])], row)[0]["st"], "unk")
        self.assertEqual(ask({A: ed(3000)}, logs, row, sids=(A, B), repos=[R])[0]["st"], "unk")
        # too early, or another kind of step
        for st in (2311, (2010, "b")):
            self.assertIn(ask({A: ed(3000)}, [log(A, st)], row)[0]["st"], ("unk", "none"))

    def test_pass_a_session_without_a_link_may_have_run(self):   # R4
        """B works in another repo and tests in this one: `cd app && npm test`."""
        def got(b, *rows, a=(1000,), kind="t", **kw):
            edits = {A: ed(3000), B: ed(3000, repo=Q)}
            return ask(edits, [log(A, *a), log(B, *[(x, kind) for x in b])], rows, sids=(A, B), **kw)
        red, ok = full(990, 10, 2, secs=5), full(950, 231, secs=5)
        self.assertEqual(got((956,), red, ok)[0]["st"], "unk")
        self.assertEqual(got((956,), red, ok, runs=[(1100, 500)])[1], ["unk"])
        self.assertEqual(got((890,), full(880, 231, secs=5))[0]["st"], "unk")      # A's own run was killed
        self.assertEqual(got((890,), fast(880, secs=5))[0]["st"], "unk")
        # B's step is older than mine, of another kind, or taken after the run began: mine
        for b, kind in ((1001, "t"), (956, "b"), (900, "t")):
            self.assertEqual(got((b,), red, ok, kind=kind)[0]["st"], "pass", (b, kind))
        # a red row keeps its owner, also over an older pass, and so does a row without a duration
        self.assertEqual(got((956,), full(990, secs=5), full(950, 231, 3, secs=5))[0]["nf"], 3)
        self.assertEqual(got((956,), run(950, n=9))[0]["st"], "pass")
        # a later pass of my own is one again
        self.assertEqual(got((956,), red, ok, full(700, 10, secs=5), a=(1000, 706))[0]["st"], "pass")

    def test_step_with_its_row_owns_no_later_one(self):   # R4
        mine, e = run(990, n=12, secs=10), {A: ed(3000), B: ed(3000)}
        for other in (full(600, 900, secs=200), full(700, 900, 3, secs=100), run(720, "fail", secs=1)):
            self.assertEqual(ask(e, [log(A, 1000)], [mine, other])[0]["n"], 12)
            self.assertEqual(ask(e, [log(A, 1000)], [mine, other], runs=[(1100, 500)])[1], ["ok"])
        # begun while mine was running: not a part of my command
        self.assertEqual(ask(e, [log(A, 1000)], [full(600, 900, secs=400), run(590, "fail", secs=300)])[0]["n"], 900)
        # a repeat within CL_WK_GAP of the step is not in the index: still mine
        self.assertEqual(ask(e, [log(A, 1000)], [mine, run(940, "fail", 12, 1, secs=5)])[0]["st"], "fail")
        # right after mine ended it may be the second half of my command: my newest result is not known
        chain = [fast(900, secs=100), full(600, 9, 1, secs=295)]
        self.assertEqual(ask(e, [log(A, 1000)], chain)[0]["st"], "unk")
        self.assertEqual(ask(e, [log(A, 1000)], chain, runs=[(1100, 500)])[1], ["unk"])

    def test_piped_rows_have_no_duration(self):   # R1 R4
        """`npm test | tail` records no duration, so the start of the row is not known."""
        got = lambda steps, *rows, **kw: card(ed(3000), [log(A, *steps)], rows, **kw)
        self.assertEqual(got([1000], run(980, n=12), run(900, "fail", 300, 4)), ("unk", None, None, None))   # a repeat the index dropped, or not mine
        self.assertEqual(got([1000, 900], run(850, n=5), run(700, "fail", 9, 2)), ("fail", 9, 2, 0))   # the older test ended last
        self.assertEqual(got([1000], run(980, "fail"), run(925, n=9)), ("unk", None, None, None))
        self.assertEqual(got([1000], run(980, "fail", 9, 1), run(945, n=9)), ("pass", 9, 0, 0))   # begun within CL_WK_GAP for sure
        self.assertEqual(got([1000, 900], run(980, "fail", 9, 1), run(870, n=9)), ("pass", 9, 0, 0))
        self.assertEqual(got([1400, 920], run(900, n=9), run(880, "fail", 9, 1)), ("unk", None, None, 0))   # one step has no row
        self.assertEqual(ask({A: ed(3000)}, [log(A, 1000)], [run(980, n=12), run(900, "fail")], runs=[(1100, 500)])[1], ["unk"])
        self.assertEqual(ask({A: ed(3000)}, [log(A, 1000)], [run(980, n=12), run(900, "fail")], runs=[(1100, 940)])[1], ["unk"])
        # of two sessions, the one whose step has no row yet; each is told when both have theirs
        two, rows = {A: ed(3000), B: ed(3000)}, [run(990, n=1, secs=9), run(920, n=2, secs=9), run(850, "fail", 9, 1)]
        for b, want in (((930, 890), [("pass", 0), ("fail", 0)]), ((930,), [("unk", None)] * 2)):
            got = SV.verdicts(two, [log(A, 1000), log(B, *b)], {R: (rows, 0)}, {s: {"repos": set(), "runs": []} for s in (A, B)}, NOW)[0]
            self.assertEqual([(got[s]["st"], got[s]["after"]) for s in (A, B)], want)

    def test_piped_row_may_belong_to_the_older_step(self):   # R1 R3
        """Two steps without a row, one row: which of them it is cannot be told, and the other one has no result."""
        e, five = {A: ed(3000, 950)}, run(850, n=5)
        self.assertEqual(ask(e, [log(A, 1000, 900)], [five], runs=[(1100, 500)]),
                         ({"st": "unk", "n": None, "nf": None, "at": NOW - 1000, "after": 1, **NO_SPAN}, ["unk"]))
        # while the other one may still be running the result stands, with the edits since the older step
        self.assertEqual(ask({A: ed(3000, 850)}, [log(A, 890, 800)], [run(750, n=5)])[0]["after"], 1)
        self.assertEqual(ask({A: ed(3000, 850)}, [log(A, 890, 800)], [run(750, n=5)])[0]["st"], "pass")
        # two agents at once: both rows are there
        both = ask(e, [log(A, 1000, 900)], [five, run(700, n=7)], runs=[(1100, 500)])
        self.assertEqual((both[0]["st"], both[0]["n"], both[0]["after"], both[1]), ("pass", 7, 1, ["ok"]))
        self.assertEqual(ask(e, [log(A, 1000, 900)], [five], runs=[(950, 500)])[1], ["unk"])   # it may have begun before the run
        # the last result decides, not the newest step that has one
        rows = [run(880, n=5, secs=20), run(700, n=7)]
        self.assertEqual(ask(e, [log(A, 1000, 900, 800)], rows, runs=[(1100, 500)])[1], ["unk"])
        # with a duration the step is known, and a repeat after a killed run is a result
        self.assertEqual(ask(e, [log(A, 1000, 900)], [run(850, n=5, secs=48)], runs=[(1100, 500)])[1], ["ok"])

    def test_ordinary_flows(self):   # R1
        """Edit, test piped, commit, edit, test piped; then two subagents that test at once."""
        e, me = {(R, f): NOW - t for f, t in zip(FILES, (2000, 1500, 1450))}, dict(log(A, 1900, 1400), commits=[[NOW - 1800, R]])
        first, second = run(1880, "fail", 9, 1), run(1300, n=10)
        early = {k: t for k, t in e.items() if t == NOW - 2000}
        self.assertEqual(card(early, [log(A, 1900)], [first]), ("fail", 9, 1, 0))
        self.assertEqual(card(e, [log(A, 1900)], [first]), ("fail", 9, 1, 2))
        self.assertEqual(card(e, [me], [first, second]), ("pass", 10, 0, 0))
        for x, y, want in ((run(700, n=5), run(600, "fail", 9, 1), "fail"), (run(700, "fail", 9, 1), run(600, n=9), "pass")):
            self.assertEqual(card(e, [log(A, 1900, 1400, 800, 790)], [first, second, x, y])[0], want)

    def test_commit_of_another_session_competes(self):   # R4
        """Its pre-commit gate writes a row and leaves no test step."""
        for ago, repo, want in ((795, R, "unk"), (740, R, "unk"), (739, R, "pass"), (803, R, "pass"), (795, Q, "pass")):
            by = dict(log(B), commits=[[NOW - ago, repo]])
            self.assertEqual(ask({A: ed(3000)}, [log(A, 860), by], [full(800, secs=50)])[0]["st"], want, (ago, repo))
        by = dict(log(B), commits=[[NOW - 795, R]])
        for row in (run(800, secs=50), chk(800, 0, "hook-test", 50, test=(0, 9, 0))):   # a session's own command, never a git hook
            self.assertEqual(ask({A: ed(3000)}, [log(A, 860), by], [row])[0]["st"], "pass")
        own = dict(log(A, 860), commits=[[NOW - 795, R]])
        self.assertEqual(ask({A: ed(3000)}, [own], [full(800, secs=50)])[0]["st"], "pass")

    def test_row_without_a_duration_competes_further_back(self):   # R4
        e = {A: ed(3000), B: ed(3000)}
        self.assertEqual(ask(e, [log(A, 700), log(B, 1200)], [run(500)])[0]["st"], "unk")
        self.assertEqual(ask(e, [log(A, 700), log(B, 1200)], [run(500, secs=190)])[0]["st"], "pass")
        self.assertEqual(ask(e, [log(A, 801)], [run(500)])[0]["st"], "unk")   # too far back to own it

    def test_unread_session_competes_and_has_no_card(self):   # R4
        """Its Bash writes are not read yet: it may be linked to the repo, so its step makes the row nobody's."""
        both, row = {A: ed(3000), B: ed(3000, repo=Q)}, [full(2000)]
        logs = [log(A, 2010), log(B, 2100)]
        self.assertEqual(ask(both, logs, row, sids=(A, B))[0]["st"], "pass")
        self.assertEqual(ask(both, logs, row, sids=(A, B), unread=(B,))[0]["st"], "unk")
        self.assertIsNone(ask(both, logs, row, unread=(A,))[0])
        self.assertEqual(ask(both, [log(B, 2100)], row, sids=(A, B), runs=[(2200, 1900)], unread=(B,))[1], ["unk"])

    def test_step_taken_while_a_foreign_gate_runs(self):   # R4
        """A commit hook of B runs the gate (no test step of B): a test A starts meanwhile did not start that gate."""
        gate = full(1000, 900, secs=600)
        self.assertEqual(ask({A: ed(3000), B: ed(3000)}, [log(A, 1300), log(B)], [gate])[0]["st"], "unk")
        self.assertEqual(ask({A: ed(3000), B: ed(3000)}, [log(A, 1602), log(B)], [gate])[0]["n"], 900)


class Gate(unittest.TestCase):
    RUN = [(1000, 500)]

    def word(self, logs, rows=(), runs=None, **kw):
        return ask({A: ed(3000), B: ed(3000)}, logs, rows, runs=runs or self.RUN, **kw)[1][0]

    def test_run_gate_none_unknown_ok(self):   # R3
        me = log(A, 710)
        self.assertEqual(self.word([log(A)]), "none")
        self.assertEqual(self.word([]), "none")   # not in a ready log = no step
        self.assertEqual(self.word([me], [full(700)]), "ok")
        self.assertEqual(self.word([me], [fast(700)]), "ok")
        self.assertEqual(self.word([me], [full(700, 9, 1)]), "ng")
        self.assertEqual(self.word([me]), "unk")                              # a step without a row
        self.assertEqual(self.word([log(A)], [full(700)]), "unk")             # a row nobody owns
        self.assertEqual(self.word([me, log(B, 720)], [full(700)]), "unk")    # or one that two can own
        self.assertEqual(self.word([me], [run(700, "unknown")]), "unk")
        self.assertEqual(self.word([log(A)], floor=NOW - 900), "unk")         # rows of that time may be cut
        self.assertEqual(self.word([log(A)], runs=[(1000, 59)]), "unk")       # the step index may be behind
        self.assertEqual(self.word([log(A)], runs=[(1000, 60)]), "none")
        self.assertEqual(self.word([log(A)], runs=[(1000, 500, "")]), "unk")  # its repo is not known
        self.assertEqual(self.word([log(A), log(B, 710)], [full(700)]), "none")   # another session's gate
        self.assertEqual(self.word([log(A, 2010)], [full(2000)]), "none")     # a gate before the run

    def test_red_test_is_not_undone_by_a_later_lint(self):   # R3
        lint = chk(600, 0, "hook-lint", lint=(0, 0, 0))
        logs = [log(A, 710, (610, "l"))]
        self.assertEqual(self.word(logs, [full(700, 9, 1), lint]), "ng")
        self.assertEqual(self.word(logs, [full(700), lint]), "ok")
        self.assertEqual(self.word([log(A, 710, 610)], [full(700, 9, 1), full(600, 9)]), "ok")

    def test_gate_begun_before_the_run_is_not_its_gate(self):   # R3
        self.assertEqual(self.word([log(A, 1410)], [full(900, secs=510)]), "unk")

    def test_killed_gate_is_not_ok(self):   # R3
        """check.sh writes no row when it is stopped: only its step says that it was started."""
        self.assertEqual(self.word([log(A, 900, 700)], [fast(890)]), "unk")
        self.assertEqual(self.word([log(A, 900, 700)], [full(890)]), "unk")
        self.assertEqual(self.word([log(A, 900, 700)], [fast(690)]), "unk")   # the gate without tests does not stand in for it
        self.assertEqual(self.word([log(A, 900, 700)], [full(690)]), "ok")
        self.assertEqual(self.word([log(A, 900, 470)], [fast(890)]), "ok")    # begun after the run
        self.assertEqual(self.word([log(A, 900, 700)], [fast(890, rc=1)]), "ng")

    def test_red_step_stays_red_in_the_run(self):   # R3
        screen = chk(900, 1, screen=(1, 8, 2))
        self.assertEqual(self.word([log(A, 910, 710)], [screen, run(700)]), "ng")
        self.assertEqual(self.word([log(A, 910, 710)], [screen, chk(700, screen=(0, 8, 0))]), "ok")

    def test_unknown_or_smaller_test_run_is_not_ok(self):   # R3
        lint = chk(600, 0, "hook-lint", lint=(0, 0, 0))
        self.assertEqual(self.word([log(A, 710, (610, "l"))], [run(700, "unknown"), lint]), "unk")
        two = [log(A, 910, 710)]
        self.assertEqual(self.word(two, [full(900, 354, 1), run(700, n=12)]), "unk")   # the red run had 354 tests
        self.assertEqual(self.word(two, [full(900, 354, 1), run(700, n=354)]), "ok")
        self.assertEqual(self.word([log(A, 910, 710, 610)], [full(900, 354, 1), run(700, n=12), full(600, 355)]), "ok")
        for red, n, want in ((354, None, "unk"), (None, 354, "unk"), (None, None, "ok")):   # one count alone compares with nothing
            self.assertEqual(self.word(two, [run(900, "fail", red), run(700, n=n)]), want, (red, n))

    def test_gate_begun_after_the_run_does_not_count(self):   # R3
        late = full(455, secs=10)
        self.assertEqual(self.word([log(A, 466)], [late]), "none")
        self.assertEqual(self.word([log(A, 910, 466)], [full(900, 9, 1), late]), "ng")
        self.assertEqual(self.word([log(A, 910, 466)], [run(900, "unknown"), late]), "unk")
        # one begun in the run counts when it ends later, and without a duration its step says when it began
        self.assertEqual(self.word([log(A, 910, 510)], [full(900), full(300, 9, 1, secs=208)]), "ng")
        self.assertEqual(self.word([log(A, 510)], [run(460)]), "ok")
        self.assertEqual(self.word([log(A, 1100)], [run(900)]), "unk")
        self.assertEqual(self.word([log(A)], [run(460)]), "unk")
        self.assertEqual(self.word([log(A)], [late]), "none")
        self.assertEqual(self.word([log(A, 510)], [run(505), run(455, "fail")]), "unk")   # the second one may have begun in the run

    def test_edits_after_the_run(self):   # R3
        def edits(e, runs=self.RUN, **kw):
            return ask({A: e} if e else {}, [log(A)], runs=runs, n=True, **kw)[1][0]
        self.assertEqual(edits(ed(900, 440)), ("none", 0))
        self.assertEqual(edits(ed(900, 439, 100)), ("none", 2))
        self.assertEqual(edits({}), ("none", 0))
        self.assertEqual(edits({(R, "notes.md"): NOW - 100}), ("none", 0))
        self.assertEqual(edits(ed(900, 100, repo=Q)), ("none", 1))   # counted in the card's repo
        self.assertEqual(edits(ed(100), unread=(A,)), ("none", None))
        for blind, want in (({R: NOW - 439}, None), ({R: NOW - 440}, 0), ({"": NOW - 1}, None), ({Q: NOW - 1}, 0)):
            self.assertEqual(edits(ed(900), blind=blind)[1], want, blind)
        self.assertEqual(edits(ed(900, repo=Q), blind={R: NOW - 1}), ("none", None))   # the run's own repo
        self.assertEqual(edits({}, runs=[(1000, 500, "")], blind={Q: NOW - 1}), ("unk", None))
        self.assertEqual(edits(ed(100), blind={R: NOW - 50}), ("none", 1))
        # the count reaches back to the end of the run: subagent files as old as that must be read
        since, sess = {}, {A: {"repos": set(), "runs": [(1, NOW - 9000, NOW - 8000, R)]}}
        SV.verdicts({A: ed(900)}, [log(A)], {}, sess, NOW, since)
        self.assertEqual(since, {A: NOW - 7940})

    def test_step_hidden_by_the_index_gap(self):   # R3
        """A step repeated within CL_WK_GAP is not stored: the one just before the run may hide a second one inside it."""
        self.assertEqual(self.word([log(A, 1040)]), "unk")
        self.assertEqual(self.word([log(A, 1100)]), "none")


class Reply(unittest.TestCase):
    """The build over the four sources: a scratch repo with a worktree, a scratch evidence file, stubbed indexes."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="sv-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo, self.wt = os.path.join(self.tmp, "secretrepo"), os.path.join(self.tmp, "secretrepo-wt")
        g = os.path.join(self.repo, ".git", "worktrees", "wt")
        for d in (g, self.wt, os.path.join(self.repo, "src")):
            os.makedirs(d)
        with open(os.path.join(self.wt, ".git"), "w", encoding="utf-8") as f:
            f.write("gitdir: %s\n" % g)
        self.ev = os.path.join(self.tmp, "evidence.jsonl")
        self.snap = [{"sid": A, "cwd": self.repo, "plrun": [
            {"name": "secretpipe", "proj": self.repo, "rid": NOW - 3000.5, "t0": NOW - 3000.5, "end": NOW - 1500,
             "past": [{"rid": NOW - 8000, "t0": NOW - 8000, "end": NOW - 7000}, {"rid": NOW - 9000, "t0": NOW - 9000, "end": 0}]}]},
            {"sid": B, "cwd": self.repo, "plat": "codex"}]
        self.files = {A: {os.path.join(self.repo, "src", "a.py"): NOW - 1000.5, os.path.join(self.wt, "src", "a.py"): NOW - 100.5,
                          "/nowhere/scratch.py": NOW - 5}, B: {os.path.join(self.repo, "src", "b.py"): NOW - 90}}
        self.log, self.builds = [log(A, 2010)], []
        self.write(dict(full(2000), v=1, repo=self.wt, head="abcdef1", dirty=False, secret="secretcmd"))
        for m in (mock.patch.object(HE, "EV_FILE", self.ev), mock.patch.object(SV, "_now", lambda: self.now),
                  mock.patch.object(SS, "sessions_snapshot", lambda: self.snap),
                  mock.patch.object(FH, "sids_files", lambda now: (self.files, self.partial, {})),
                  mock.patch.object(FH, "sids_times", lambda keep, now: {p: v for p, v in self.times.items() if keep(p)}),
                  mock.patch.object(LP, "_sid_transcript", lambda sid: sid),
                  mock.patch.object(WR, "session_tests", lambda fp, cwd, old=False: self.tests),
                  mock.patch.object(WR, "session_writes", lambda fp, cwd, old=False: ({}, {}, 0)),
                  mock.patch.object(CL, "work_log", lambda: self.builds.append(1) or (self.ready, self.log)),
                  mock.patch.dict(SV._SV, {"at": 0.0, "v": None})):
            m.start()
            self.addCleanup(m.stop)
        self.now, self.partial, self.ready, self.times, self.tests = NOW, False, True, {}, []

    def write(self, *rows):
        with open(self.ev, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)

    def route(self):
        got = []
        h = type("H", (), {"_raw_json": lambda _s, code, out: got.append((code, out))})()
        RG._GitRoutes._g_session_verdict(h, None)
        return got[0]

    def test_reply_keys_and_types(self):   # R5
        before = sorted(os.path.join(d, x) for d, ds, fs in os.walk(self.tmp) for x in ds + fs)
        code, out = self.route()
        self.assertEqual((code, sorted(out), out["ok"], out["ready"]), (200, ["ok", "ready", "rows", "runs"], True, True))
        # a file edited in two checkouts counts once; the scratch file outside a repo and the Codex session say nothing
        self.assertEqual(out["rows"], {A: {"st": "pass", "n": 100, "nf": None, "at": NOW - 2000, "after": 1, **NO_SPAN}})
        self.assertEqual(out["runs"], {A: [[NOW - 3000.5, "ok", 1], [NOW - 8000, "none", 1]]})
        self.assertEqual({type(v) for k, v in out["rows"][A].items() if k in ("n", "at", "after")}, {int})
        self.assertIsNone(re.search(r"secret|nowhere|\.py|/", json.dumps(out)))
        # a failed run of 120 tests, a test file changed by Edit and one by Bash, then the pass
        self.write(*[dict(r, v=1, repo=self.wt) for r in (full(2500, 120, 1), full(2000))])
        self.log = [log(A, 2510, 2010)]
        self.times = {os.path.join(self.wt, "tests", "test_secret.py"): [(NOW - 2300, A)], os.path.join(self.wt, "src", "a.py"): [(NOW - 2300, A)]}
        self.tests = [(NOW - 2200, NOW - 2199, os.path.join(self.wt, "tests", "test_b.py"), True)]
        for unread, want in ((False, {"tfiles": 2, "tmore": False, "tfrom": 120}), (True, {"tfiles": 1, "tmore": True, "tfrom": 120})):
            self.tests = None if unread else self.tests
            SV._SV.update(at=0.0, v=None)
            row = self.route()[1]["rows"][A]
            self.assertEqual((sorted(row), {k: row[k] for k in want}), (["after", "at", "n", "nf", "st", "tfiles", "tfrom", "tmore"], want))
            self.assertEqual([type(row[k]) for k in want], [int, bool, int])
            self.assertIsNone(re.search(r"secret|\.py|/", json.dumps(row)))
        self.write(dict(full(2000), v=1, repo=self.wt, head="abcdef1", dirty=False, secret="secretcmd"))
        self.assertEqual(sorted(os.path.join(d, x) for d, ds, fs in os.walk(self.tmp) for x in ds + fs), before)

    def test_pass_in_one_checkout_says_nothing_about_another(self):   # R1
        """The row ran in the worktree."""
        for where, want in ((self.wt, 0), (self.repo, None)):
            self.files = {A: {os.path.join(where, "src", "a.py"): NOW - 5000}}
            SV._SV.update(at=0.0, v=None)
            got = self.route()[1]["rows"][A]
            self.assertEqual((got["st"], got["after"]), ("pass", want))

    def test_unnamed_write_in_a_worktree_is_in_its_repo(self):   # R1
        self.files = {A: {os.path.join(self.wt, "src", "a.py"): NOW - 5000}}
        for root, want in ((self.wt, None), (self.tmp, 0)):
            SV._SV.update(at=0.0, v=None)
            with mock.patch.object(WR, "session_writes", lambda fp, cwd, old=False, root=root: ({}, {root: NOW - 50}, 0)):
                self.assertEqual(self.route()[1]["rows"][A]["after"], want)

    def test_edit_in_a_removed_folder_is_not_a_zero(self):   # R1
        """No git root is found any more: it may have been a worktree of this repo."""
        a = os.path.join(self.wt, "src", "a.py")
        for p, want in (("/nowhere/app-wt/src/a.py", None), ("/nowhere/app-wt/tests/a.csv", None), ("/nowhere/app-wt/notes.md", 0), (os.path.join(self.tmp, "gone", "a.py"), 0)):
            self.files = {A: {a: NOW - 5000, p: NOW - 50}}
            SV._SV.update(at=0.0, v=None)
            self.assertEqual(self.route()[1]["rows"][A]["after"], want, p)

    def test_session_that_only_tests_there_competes(self):   # R4
        self.snap.append({"sid": C, "cwd": os.path.join(self.repo, "src"), "plat": "cc"})
        self.log.append(log(C, 2050))
        out = self.route()[1]
        self.assertEqual((out["rows"][A]["st"], out["runs"][A][0][1]), ("unk", "unk"))

    def test_not_ready_is_empty_and_not_kept(self):   # R5
        empty = {"ok": True, "ready": False, "rows": {}, "runs": {}}
        for k, bad, good in (("partial", True, False), ("ready", False, True), ("snap", None, self.snap)):
            setattr(self, k, bad)
            self.assertEqual(self.route(), (200, empty), k)
            setattr(self, k, good)
        self.assertTrue(self.route()[1]["ready"])

    def test_evidence_floor_reaches_the_run_word(self):   # R3
        old = {"v": 1, "kind": "check", "ts": NOW - 4000, "mode": "fast", "repo": self.repo, "rc": 0, "steps": []}
        self.write(*[dict(old, ts=NOW - 4000 + i) for i in range(HE.EV_KEEP)])
        self.log = []
        self.assertEqual(self.route()[1]["runs"], {A: [[NOW - 3000.5, "none", 1], [NOW - 8000, "unk", 1]]})

    def test_error_holds_no_path(self):   # R5
        with mock.patch.object(CL, "work_log", side_effect=OSError(2, "No such file", "/w/secretrepo/x")):
            code, out = self.route()
        self.assertEqual((code, out), (500, {"ok": False, "err": "Failed (FileNotFoundError)"}))
        self.assertTrue(self.route()[1]["ready"])   # the lock is free again

    def test_state_does_not_use_it(self):   # R5
        users = []
        for d, _ds, fs in os.walk(os.path.join(ROOT, "chouette")):
            for n in fs:
                if n.endswith(".py"):
                    with open(os.path.join(d, n), encoding="utf-8") as f:
                        if re.search(r"^\s*(?:from|import)\b.*\bsess_verdict\b", f.read(), re.M):
                            users.append(n)
        self.assertEqual(sorted(users), ["routes_git.py", "session_changes.py"])   # session_changes: its own route, not state() either
        first = self.route()[1]
        self.now = NOW + SV.SV_TTL - 1
        self.assertIs(self.route()[1], first)
        self.assertEqual(len(self.builds), 1)
        self.now = NOW + SV.SV_TTL
        self.route()
        self.assertEqual(len(self.builds), 2)

    def test_route_is_registered(self):   # R5
        with open(os.path.join(ROOT, "chouette", "routes_get.py"), encoding="utf-8") as f:
            self.assertIn('"/api/session/verdict": _GitRoutes._g_session_verdict,', f.read())


class Bash(unittest.TestCase):
    """Code files written through Bash: transcript line -> write_repos.session_writes -> the reply. Scratch transcripts and repo."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="svb-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo, self.fp = os.path.join(self.tmp, "u", "app"), os.path.join(self.tmp, "proj", A + ".jsonl")
        for d in (os.path.join(self.repo, ".git"), os.path.join(self.repo, "src"), os.path.dirname(self.fp)):
            os.makedirs(d)
        self.git = []

        def git(root, args, *a, **k):   # only `check-ignore -- <rel>...` is asked: build/ is ignored
            self.git.append(root)
            hit = [x for x in args[2:] if x.startswith("build/")]
            return subprocess.CompletedProcess(args, 0 if hit else 1, "\n".join(hit), "")
        for m in [mock.patch.object(GI, "_git_run", git), mock.patch.object(GI, "_HOME", os.path.join(self.tmp, "u")),
                  mock.patch.object(GI, "_PATH_RE", GI._path_re(self.tmp)), mock.patch.object(GI, "_GITROOT", {}),
                  mock.patch.object(GI, "_GITROOT_MISS", MEMO.BoundedMemo(64)), mock.patch.object(WR, "_now", lambda: NOW),
                  mock.patch.object(WR, "_WR_PENDING", {}), mock.patch.object(WR._WR_BG, "_on", set()),
                  mock.patch.object(WR._WR_BG, "spawn", MEMO.run_inline), mock.patch.object(SV, "_now", lambda: NOW),
                  mock.patch.dict(SV._SV, {"at": 0.0, "v": None}), mock.patch.object(HE, "EV_FILE", os.path.join(self.tmp, "ev.jsonl")),
                  mock.patch.object(LP, "_sid_transcript", lambda sid: self.fp),
                  mock.patch.object(SS, "sessions_snapshot", lambda: [{"sid": A, "cwd": self.repo, "plat": "cc"}]),
                  mock.patch.object(FH, "sids_files", lambda now: ({A: self.files}, False, {})),
                  mock.patch.object(FH, "sids_times", lambda keep, now: {p: v for p, v in self.times.items() if keep(p)}),
                  mock.patch.object(CL, "work_log", lambda: (True, [log(A, 1010)]))] + [
                  mock.patch.object(WR, n, MEMO.BoundedMemo(64)) for n in ("_WR_FILE", "_WR_OLD", "_WR_SUBS", "_WR_OUT", "_WR_RP", "_WR_IGN")]:
            m.start()
            self.addCleanup(m.stop)
        self.files, self.times = {}, {}
        with open(HE.EV_FILE, "w", encoding="utf-8") as f:
            f.write(json.dumps(dict(full(1000), v=1, repo=self.repo)) + "\n")

    def touch(self, *rels):
        for r in rels:
            p = os.path.join(self.repo, r)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8"):
                pass

    def bash(self, *calls, fp=None, mt=NOW, **top):
        """Append Bash calls (age, command) to a transcript."""
        fp = fp or self.fp
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "a", encoding="utf-8") as f:
            for ago, cmd in calls:
                ts = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - ago))
                f.write(json.dumps(dict({"type": "assistant", "timestamp": ts, "cwd": self.repo, "message": {"usage": {}, "content": [
                    {"type": "tool_use", "id": "x", "name": "Bash", "input": {"command": cmd}}]}}, **top)) + "\n")
        os.utime(fp, (mt, mt))

    def sub(self, name="agent-1"):
        return os.path.join(self.fp[:-6], "subagents", name + ".jsonl")

    def wrote(self, cmd, blind=False):
        """Files counted for one command: rel paths under the repo, after the same filter as the reply; `blind`: the repos with a
        write whose files are not known instead."""
        for m in (WR._WR_FILE, WR._WR_OUT, WR._WR_SUBS):
            m.clear()
        if os.path.exists(self.fp):
            os.unlink(self.fp)
        self.bash((500, cmd))
        got, _co, un = SV._edits({}, {A: WR.session_writes(self.fp, self.repo)[:2]}, {})
        return sorted(un.get(A, {})) if blind else sorted(rel for _r, rel in got.get(A, {}))

    def reply(self):
        SV._SV.update(at=0.0, v=None)
        v = SV.session_verdict()[1]
        self.assertTrue(v["ready"])
        return v["rows"].get(A)

    def test_each_write_form(self):   # R1
        self.touch("src/old.py", "lib/x.py", "lib/y.py", "app/[id]/page.tsx")
        for cmd, want in (
                ("echo 1 > src/a.py", ["src/a.py"]), ("echo 1 >> src/a.py 2>&1", ["src/a.py"]), ("cd src && echo 1 > a.py", ["src/a.py"]),
                ("cat x | tee src/a.py src/b.js", ["src/a.py", "src/b.js"]), ("sed -i '' 's/a/b/' src/a.py", ["src/a.py"]),
                ("sed -i.bak s/a/b/ src/a.py", ["src/a.py"]), ("cp /tmp/x.py src/a.py", ["src/a.py"]),
                ("mv src/tmp.py src/a.py", ["src/a.py", "src/tmp.py"]), ("cat > src/a.py <<'EOF'\nrm src/b.py\nEOF", ["src/a.py"]),
                ("python3 - <<'EOF'\nopen('src/a.py', 'w').write('x')\nEOF", ["src/a.py"]),
                ("python3 -c \"from pathlib import Path; Path('src/a.py').write_text('x')\"", ["src/a.py"]),
                ("curl -fsSLo src/a.py http://x", ["src/a.py"]), ("curl http://x --output=src/a.py", ["src/a.py"]), ("curl -osrc/a.py http://x", ["src/a.py"]),
                ("wget -qO src/a.py http://x", ["src/a.py"]), ("install -m 755 /tmp/x.py src/a.py", ["src/a.py"]), ("install /tmp/x.py lib", ["lib/x.py"]),
                ("ln -sf /tmp/x.py src/a.py", ["src/a.py"]), ("cd lib && ln -s /tmp/x.py", ["lib/x.py"]), ("gsed -i s/a/b/ src/a.py", ["src/a.py"]),
                ("F=src/a.py; echo 1 > $F", ["src/a.py"]), ("bash -c 'echo 1 > src/a.py'", ["src/a.py"]),
                # into a folder: the files that are there now
                ("cp /tmp/x.py /tmp/gone.py lib/", ["lib/x.py"]), ("mv -t lib /tmp/y.py", ["lib/y.py"]),
                ("sed -i s/a/b/ 'app/[id]/page.tsx'", ["app/[id]/page.tsx"]),
                # a file removed or moved away is a changed one
                ("rm src/a.py", ["src/a.py"]), ("rm -r lib", ["lib"]), ("echo 1 > src/a.py; mv src/a.py /tmp/b.py", ["src/a.py"]),
                ("python3 -c \"import os; os.remove('src/a.py')\"", ["src/a.py"]),
                ("rm src/a.py; echo 1 > src/a.py", ["src/a.py"]), ("echo 1 > src/a.py; touch src/a.py", ["src/a.py"]),
                ("python3 -c \"import os; os.remove('src/a.py'); open('src/a.py', 'w')\"", ["src/a.py"])):
            self.assertEqual(self.wrote(cmd), want, cmd)

    def test_not_counted(self):   # R1
        self.touch("lib/x.py")
        os.makedirs(os.path.join(self.repo, "dst"))
        for cmd in ("rm -rf build", "rm -r docs", "rm notes.md", "rm -rf .claude/worktrees/w1", "install -d src/x src/y.d", "mkdir -p src/new.d", "touch src/a.py", "git checkout -- src/a.py", "git merge x", "git stash",
                    "git commit -am x", "git mv src/a.py src/b.py", "sed s/a/b/ src/a.py", "sed -i s/a/b/ src/*.py", "echo 1 > src/{a,b}.py",
                    "echo 1 > $OUT/a.py", "for f in a b; do echo 1 > $f.py; done", "echo 1 > build/a.py", "echo 1 > /tmp/a.py",
                    "echo 1 > .git/hooks/x", "cp -r lib dst", "cp -r lib gone", "echo 1 > README.md", "echo 1 > docs/a.js", "npm test > /dev/null",
                    "python3 fix.py", "ls | xargs sed -i s/a/b/",
                    "python3 -c \"import os; os.makedirs('src/new.d')\"", "python3 -c \"open('src/a.py').read()\""):
            self.assertEqual(self.wrote(cmd), [], cmd)

    BLIND = ("sed -i s/a/b/ src/*.py", "echo 1 > src/{a,b}.py", "rm src/*.py", "for f in a b; do echo 1 > src/$f.py; done",
             "ls | xargs sed -i s/a/b/", "ls | xargs rm", "ls src | xargs -I{} cp {} lib", "ls | xargs -n1 mv -t lib", "cp -r /tmp/x lib",
             "cp /tmp/*.py lib", "cp -r lib gone", "mv src/$F lib/x.py",
             "git checkout x", "git checkout -- src/a.py", "git switch x", "git merge x", "git rebase x", "git reset --hard", "git restore .",
             "git checkout -b x other", "git checkout -b x origin/main -q", "git checkout -b $X", "git checkout -b", "git checkout -b x -f", "git checkout x -b y",
             "git switch -c x other", "git switch -c $X", "git switch --orphan x", "echo other | xargs git checkout -b x",
             "git reset --merge", "git reset --keep HEAD~1", "git reset -q --hard x", "git reset --har", "git reset $MODE", "git merge --abort", "git rebase --abort",
             "git restore --staged --worktree .", "git restore -S -W .", "git restore -SW .", "git restore --staged $F", "git stash push -k", "git stash apply",
             "git stash branch x", "git reset && git merge x",
             "git apply x.diff", "git stash", "git stash pop", "git cherry-pick x", "git revert x", "git am x", "git pull", "git mv src/a.py src/b.py",
             "git rm src/a.py", "git clean -fd", "git -C src/.. merge x", "bash -c 'git merge x'", "bash -c 'bash -c \"bash -c \\\"git merge x\\\"\"'",
             "python3 - <<'EOF'\np = 'src/a.py'\nopen(p, 'w').write('x')\nEOF",
             "python3 -c \"import os; os.replace('/tmp/a', 'src/a.py')\"", "node -e \"fs.copyFileSync(a, b)\"",
             "python3 -c \"open('notes.md', 'w'); p.write_text('x')\"",
             "find . -name '*.py' -delete", "find src -name '*.py' -exec sed -i s/a/b/ {} +", "npx eslint --fix src", "npx prettier --write .",
             "python3 -m black .", "ruff format", "gofmt -w .", "cargo fmt", "patch -p1 < x.diff", "rsync -a /tmp/x/ src/",
             "curl -O http://x/a.py", "curl -sLO http://x/a.py", "curl -XPOST -O http://x/a.py", "wget http://x/a.py", "ln -s /tmp/gone.py lib", "gsed -i s/a/b/ src/*.py", "ls | xargs gsed -i s/a/b/",
             "clang-format -i src/a.c", "tar xzf /tmp/x.tgz", "tar -C src -xf /tmp/x.tar", "tar --extract -f x.tar", "unzip -o x.zip", "unzip x.zip -d src",
             "git submodule update --init", "git bisect start", "git bisect good", "git bisect bad x", "git bisect reset", "git apply --stat --apply x.diff",
             "echo 'x > src/a.py")

    def test_write_that_cannot_be_named(self):   # R1
        self.touch("lib/x.py")
        for cmd in self.BLIND:
            self.assertEqual(self.wrote(cmd, blind=True), [self.repo], cmd)
        for cmd in ("echo 1 > $OUT/a.py", "curl -o $OUT/a.py http://x", "cd $D && echo 1 > a.py", "git -C $D merge x", "cd $D && git merge x",
                    "cd / && python3 -c \"p.write_text('x')\""):   # in any repo
            self.assertEqual(self.wrote(cmd, blind=True), [""], cmd)

    READS = ("git commit -am x", "git add -A", "git push", "git fetch", "git tag v1", "git branch x", "git branch -D x", "git stash list",
                    "git checkout -b x", "git checkout -q -b x", "git switch -c x", "git switch --create x", "git reset", "git reset -q", "git reset HEAD~1",
                    "git reset --soft HEAD~1", "git reset --mixed", "git reset HEAD -- src/a.py", "git reset src/a.py", "git restore --staged .",
                    "git restore -S src/a.py", "git restore --staged --source=HEAD~1 src/a.py", "git stash show -p", "git stash drop", "git stash drop stash@{1}",
                    "cd $D && git stash list", "cd $D && git reset", "cd $D && git apply --check x.diff",
                    "git apply --check x.diff", "git clean -n", "git status", "git submodule status", "git bisect log",
                    "curl -s http://x", "curl -s -o /dev/null -w '%{http_code}' http://x", "curl -o - http://x", "curl -Lo /tmp/x.py http://x", "wget -qO- http://x",
                    "wget -O /tmp/x http://x", "npm install", "install -d src/x src/y.d", "wget --spider http://x", "tar tzf x.tgz", "tar czf /tmp/x.tgz src", "tar xf x.tar -C /tmp", "unzip -l x.zip",
                    "unzip x.zip -d /tmp/x", "gsed -n 1p src/a.py", "clang-format src/a.c", "ln -s src/a.py /tmp/l.py", "git diff", "git log --stat", "mkdir -p $D/src", "touch src/*.py",
                    "echo 1 > src/a.py", "cp /tmp/x.py src/a.py", "rm src/a.py", "npm test > /tmp/x-$N.log 2>&1", "rm /tmp/x/*.py",
                    "echo 1 > $TMPDIR/a.py", "echo 1 > ${TMPDIR}/a.py", "ls | xargs grep x", "ls | xargs sed -n 1p; echo 1 > src/a.py",
                    "find . -name x -exec grep y {} +", "npx eslint src", "ruff check", "python3 -m black --check .", "gofmt -l .", "grep black x",
                    "git commit -m 'run eslint --fix'", "python3 -c \"import os; os.makedirs(d); open('src/a.py', 'w')\"", "python3 -m unittest",
             "curl -XPOST http://x", "curl -sXPOST http://x", "curl -uFOO:x http://x", "curl -HOrigin:x http://x", "curl -s -do=1 http://x",
             "wget --spider -UMOZ http://x")

    def test_command_that_changes_no_unnamed_file(self):   # R1
        self.touch("lib/x.py")
        for cmd in self.READS:
            self.assertEqual(self.wrote(cmd, blind=True), [], cmd)

    def test_blind_does_not_change_the_result(self):   # R5
        """The other readers of the parser pass no list."""
        only = ("git ls-files | xargs sed -n 1,5p; curl -s x", "ls | xargs sed -n 1p | tar tf x", "ls | xargs perl -ne 1; ln -s a b",
                "ls | xargs sed p; find . -delete", "ls | xargs sed p; git bisect start", "mkdir d; mv a.py b.py; curl -o c x", "ls | xargs rm; wget x")
        for cmd in only + self.BLIND + self.READS:
            for cwd in ("/r", ""):
                kinds = lambda got: [(type(p).__name__, str(p)) for p in got]
                self.assertEqual(kinds(WS.write_targets(cmd, cwd, 0, [])), kinds(WS.write_targets(cmd, cwd)), cmd)
        self.assertEqual(WS.write_targets(only[0], "/r", 0, []), [])

    def test_zero_after_an_unnamed_write(self):   # R1
        """The normal case after a pass is a commit: it stays a zero. A merge, or a script whose files are not known, does not."""
        self.files = {os.path.join(self.repo, "src", "a.py"): NOW - 5000}
        snap = [{"sid": A, "cwd": self.repo, "plat": "cc", "plrun": [{"rid": 1, "t0": NOW - 1100, "end": NOW - 800, "proj": self.repo, "past": []}]}]
        with mock.patch.object(SS, "sessions_snapshot", lambda: snap):
            for i, (cmd, want) in enumerate((("git commit -am x; git push", 0), ("git merge x", None), ("echo 1 > src/b.py", 1))):
                self.bash((600 - i, cmd), mt=NOW + i)
                self.assertEqual(self.reply()["after"], want, cmd)
                self.assertEqual(SV._SV["v"]["runs"][A], [[1, "ok", want]], cmd)

    def test_unnamed_writes_keep_a_root_and_a_time_only(self):   # R5
        self.bash((700, "git merge x"), (600, "rm src/secret*.py"), (500, "echo 1 > /tmp/$X"))
        self.assertEqual(WR.session_writes(self.fp, self.repo), ({}, {self.repo: NOW - 600}, 0))
        with mock.patch.object(WR, "WR_FW_MAX", 1):   # a write dropped by the cap is older: the newest time stays
            self.bash((650, "echo 1 > src/a.py"), (550, "echo 1 > src/b.py"), mt=NOW + 1)
            self.assertEqual(WR.session_writes(self.fp, self.repo)[1], {self.repo: NOW - 600})
        self.bash((400, "git merge y"), fp=self.sub())
        WR._WR_SUBS.clear()
        WR._WR_OUT.clear()
        self.assertEqual(WR.session_writes(self.fp, self.repo)[1], {self.repo: NOW - 400})

    def test_bash_edit_after_a_pass(self):   # R1
        self.bash((2000, "echo 1 > src/a.py"))
        self.assertEqual(self.reply(), {"st": "pass", "n": 100, "nf": None, "at": NOW - 1000, "after": 0, **NO_SPAN})
        self.bash((500, "sed -i s/a/b/ src/a.py"), (400, "echo 1 > notes.md; echo 1 > /tmp/b.py"), mt=NOW + 1)
        self.assertEqual(self.reply()["after"], 1)
        # the same file by Edit and by Bash counts once, the newest time wins
        self.files = {os.path.join(self.repo, "src", "a.py"): NOW - 300, os.path.join(self.repo, "src", "b.py"): NOW - 5000}
        self.assertEqual(self.reply()["after"], 1)

    def test_write_and_test_in_one_command(self):   # R1
        """The write is as old as the step of its own test run: it was in that run."""
        self.bash((1010, "sed -i s/a/b/ src/a.py && bash scripts/check.sh"))
        self.assertEqual(self.reply()["after"], 0)
        self.assertEqual(card(ed(510), [log(A, 510)], [run(500, secs=10.6)])[3], 0)

    def test_docs_and_scratch_only_have_no_row(self):   # R2
        self.bash((500, "echo 1 > README.md; echo 1 > docs/a.js; echo 1 > /tmp/x.py; echo 1 > build/a.py; rm notes.md"))
        self.assertIsNone(self.reply())

    def test_subagent_write_is_its_parents(self):   # R4
        self.bash((2000, "ls"))
        self.bash((500, "echo 1 > src/a.py"), fp=self.sub())
        self.assertEqual(self.reply()["after"], 1)
        # removed by the main agent later: still one changed file
        self.bash((400, "rm src/a.py"), mt=NOW + 1)
        self.assertEqual(self.reply()["after"], 1)

    def test_repeated_lines_are_not_new_writes(self):   # R1
        self.bash((500, "echo 1 > src/a.py"), forkedFrom={"sessionId": B})
        self.bash((500, "echo 1 > src/b.py"), message={"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "echo 1 > src/b.py"}}]})
        self.assertIsNone(self.reply())

    def test_cold_scan_is_not_a_zero(self):   # R2
        self.files = {os.path.join(self.repo, "src", "b.py"): NOW - 5000}
        self.bash((500, "echo 1 > src/a.py"))
        started = []
        with mock.patch.object(WR._WR_BG, "spawn", started.append), mock.patch.object(WR, "WR_INLINE_MAX", 10):
            self.assertIsNone(WR.session_writes(self.fp, self.repo))
            self.assertIsNone(self.reply())   # no line, not «no edits recorded after»; the reply itself is ready
            started[0]()
            self.assertEqual(self.reply()["after"], 1)

    def test_unreadable_transcript_is_unknown(self):   # R2
        self.assertIsNone(WR.session_writes(os.path.join(self.tmp, "gone.jsonl"), self.repo))
        self.assertIsNone(WR.session_writes("", self.repo))
        self.bash((500, "echo 1 > src/a.py"))
        with mock.patch.object(WR, "open", side_effect=PermissionError(13, "no"), create=True), mock.patch.object(WR, "warn_once"):
            self.assertIsNone(WR.session_writes(self.fp, self.repo))

    def test_old_subagent_files_are_read_when_the_answer_needs_them(self):   # R2
        day = WR.WR_KEEP_S
        self.assertEqual(WR.WR_FW_KEEP_S, FH.FH_KEEP_S)
        self.bash((500, "echo 1 > src/a.py"))
        self.bash((2 * day, "echo 1 > src/b.py"), fp=self.sub("agent-old"), mt=NOW - 2 * day)
        self.bash((8 * day, "echo 1 > src/c.py"), fp=self.sub("agent-older"), mt=NOW - 8 * day)
        b = os.path.join(self.repo, "src", "b.py")
        got, _un, floor = WR.session_writes(self.fp, self.repo)
        self.assertEqual((b in got, floor), (False, NOW - day))
        self.assertEqual((self.reply()["after"], len(WR._WR_OLD)), (1, 0))   # the test is newer than the unread files
        # a test older than them: read off-thread first, nothing is said until then
        started = []
        with open(HE.EV_FILE, "w", encoding="utf-8") as f:
            f.write(json.dumps(dict(full(3 * day), v=1, repo=self.repo)) + "\n")
        with mock.patch.object(CL, "work_log", lambda: (True, [log(A, 3 * day + 10)])):
            with mock.patch.object(WR._WR_BG, "spawn", started.append):
                self.assertIsNone(self.reply())
            started[0]()
            self.assertEqual(self.reply()["after"], 2)
        got, _un, floor = WR.session_writes(self.fp, self.repo)
        self.assertEqual((sorted(os.path.basename(p) for p in got), floor), (["a.py", "b.py"], 0))
        self.assertEqual([os.path.basename(p) for p in WR._WR_OLD], ["agent-old.jsonl"])   # not among the live files, none past 7 days

    def test_old_files_do_not_touch_the_row_keys(self):   # R5
        self.bash((500, "echo 1 > src/a.py"))
        old = os.path.join(self.tmp, "u", "other")
        os.makedirs(os.path.join(old, ".git"))
        self.bash((2 * WR.WR_KEEP_S, "echo 1 > %s/b.py" % old), fp=self.sub("agent-old"), mt=NOW - 2 * WR.WR_KEEP_S)
        WR.session_writes(self.fp, self.repo, old=True)
        self.assertEqual(WR.session_wrepos(self.fp, NOW, self.repo), [self.repo])
        self.assertEqual(WR.session_ewrepos(self.fp, NOW, self.repo), [self.repo])

    def test_bounded_and_scan_makes_no_git_call_per_file(self):   # R5
        with mock.patch.object(WR, "WR_FW_MAX", 5):
            self.bash(*[(500 - i, "echo 1 > src/f%d.py" % i) for i in range(9)])
            got = WR.session_writes(self.fp, self.repo)[0]
            self.assertEqual(WR.session_writes(self.fp, self.repo)[1], {self.repo: NOW - 497})   # the newest one that was dropped
        self.assertEqual(sorted(os.path.basename(p) for p in got), ["f%d.py" % i for i in range(4, 9)])
        n = len(self.git)
        self.bash((100, "echo 1 > src/new.py"), mt=NOW + 1)
        WR.session_wrepos(self.fp, NOW + 1, self.repo)   # the poll's own call: the ignore check waits for the route
        self.assertEqual(len(self.git), n)

    def test_one_file_in_a_removed_worktree_counts_once(self):   # R1
        self.files = {os.path.join(self.repo, "src", "a.py"): NOW - 500}
        self.bash((400, "echo 1 > '%s/.claude/worktrees/w1/src/a.py'" % self.repo))
        self.assertEqual(self.reply()["after"], 1)

    def test_nothing_on_disk_and_no_path_in_the_reply(self):   # R5
        self.bash((500, "echo 1 > src/secretname.py"))
        before = sorted(os.path.join(d, x) for d, ds, fs in os.walk(self.tmp) for x in ds + fs)
        SV._SV.update(at=0.0, v=None)
        out = json.dumps(SV.session_verdict()[1])
        self.assertIn('"after": 1', out)
        self.assertIsNone(re.search(r"secret|\.py|/|echo", out))
        self.assertEqual(sorted(os.path.join(d, x) for d, ds, fs in os.walk(self.tmp) for x in ds + fs), before)
        users = []
        for n in sorted(os.listdir(os.path.join(ROOT, "chouette"))):
            if n.endswith(".py"):
                with open(os.path.join(ROOT, "chouette", n), encoding="utf-8") as f:
                    if re.search(r"\bsession_writes\s*\(", f.read()):
                        users.append(n)
        self.assertEqual(users, ["sess_verdict.py", "write_repos.py"])

    def test_markers_are_plain_paths_for_other_readers(self):   # R5
        got = WS.write_targets("mkdir d; mv a.py b.py; rm c.py; touch e.py; cp x.py y.py", "/r")
        self.assertEqual(got, [os.path.normpath(p) for p in ("/r/d", "/r/b.py", "/r/a.py", "/r/c.py", "/r/e.py", "/r/y.py")])

    def test_windows_paths(self):   # R1
        """The folder of a glob in an absolute Windows path, and a Git Bash `/tmp` path: neither is «any repo»."""
        with mock.patch.object(WS, "os", types.SimpleNamespace(path=ntpath, sep="\\")):
            self.assertEqual(WS._folder("C:\\r\\src\\*.py", ""), "C:\\r\\src")
            self.assertEqual(WS._folder("src/*.py", "C:\\r"), "C:\\r\\src")
            self.assertEqual(WS._folder("$X/a.py", "C:\\r"), "")
            self.assertEqual(WS._abs("/tmp/x.py", "C:\\r"), "\\tmp\\x.py")
            self.assertEqual(WS.write_targets("sed -i s/a/b/ src/a.py", "C:\\r"), ["C:\\r\\src\\a.py"])


if __name__ == "__main__":
    unittest.main()
