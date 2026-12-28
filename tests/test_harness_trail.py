"""Harness «Red→Green»/«Pass stability» trail (chouette/harness_trail.py). `_git` and `_now` are patched; no real git runs."""
import unittest
from unittest import mock

from tests._load import load, chouette

load()
TR = chouette("harness_trail")
HEAD = "f" * 40


def _row(ts, mode, rc, head="aaaa111", dirty=False, steps=None):
    steps = steps if steps is not None else [("tests", rc)]
    return {"kind": "check", "ts": ts, "mode": mode, "head": head, "dirty": dirty, "rc": rc,
            "steps": [{"name": n, "rc": r, "n": 1, "failed": int(r != 0), "secs": 1.0} for n, r in steps]}


def _newest_first(*rows):
    return sorted(rows, key=lambda r: -r["ts"])


class FakeGit(object):
    """Answers by command; `fail` makes every call a git failure."""

    def __init__(self, gone=(), reverted=(), count=3, fail=False):
        self.calls, self.gone, self.reverted, self.count, self.fail = [], set(gone), set(reverted), count, fail

    def __call__(self, repo, args):
        self.calls.append(list(args))
        if self.fail:
            return None
        cmd = args[0]
        if cmd == "rev-parse" and args[-1] == "HEAD":
            return 0, HEAD + "\n"
        if cmd == "merge-base":
            return (1, "") if args[2] in self.gone else (0, "")
        if cmd == "rev-parse":
            return 0, "1" * 40 + "\n"   # tree of <head>^
        if cmd == "log":
            h = args[-1].split("..")[0]
            tree = "1" * 40 if h in self.reverted else "2" * 40
            return 0, "%s\t%s\n" % ("9" * 40, tree)
        if cmd == "rev-list":
            return 0, "%d\n" % self.count
        return 128, ""


class TrailTest(unittest.TestCase):
    def setUp(self):
        self.saved = (TR._git, TR._now)
        TR._now = lambda: 1000.0
        TR._TR_CACHE.clear()
        self.git = FakeGit()
        TR._git = self.git

    def tearDown(self):
        TR._git, TR._now = self.saved
        TR._TR_CACHE.clear()

    def test_keys_pinned(self):
        t = TR.trail(_newest_first(_row(1, "fast", 1, head="aaaa111"), _row(2, "fast", 0, head="bbbb222")), "/r")
        self.assertEqual(sorted(t), ["fixes", "held"])
        self.assertEqual(sorted(t["fixes"][0]), ["commits", "fail", "flipped", "mode", "pass", "still"])
        self.assertEqual(sorted(t["fixes"][0]["fail"]), ["dirty", "head", "ts"])
        self.assertEqual(sorted(t["held"][0]), ["at", "dirty", "git", "head", "mode", "state", "steps", "ts"])
        self.assertEqual(t["fixes"][0]["commits"], 3)

    def test_pairs_per_mode_only(self):
        t = TR.trail(_newest_first(_row(1, "fast", 1), _row(2, "full", 0)), "/r", git=False)
        self.assertEqual(t["fixes"], [])
        t = TR.trail(_newest_first(_row(1, "fast", 1), _row(2, "full", 0), _row(3, "fast", 0)), "/r", git=False)
        self.assertEqual([(f["mode"], f["fail"]["ts"], f["pass"]["ts"]) for f in t["fixes"]], [("fast", 1, 3)])

    def test_pairs_same_runner(self):   # R2
        def row(ts, tool, rc):
            r = _row(ts, "hook-test", rc, steps=[("test", rc)])
            r["steps"][0].update({"runner": tool} if tool else {})
            return r

        def got(*rows):
            rows = _newest_first(*(row(i + 1, *r) for i, r in enumerate(rows)))
            t = TR.trail(rows, "/r", git=False)
            self.assertEqual(TR.report(rows, "/r", git=False)["counts"]["caught"], len(t["fixes"]))
            return [(f["fail"]["ts"], f["pass"]["ts"]) for f in t["fixes"]], [(h["ts"], h["state"], h["at"]) for h in t["held"]]
        P, J = "pytest", "jest"
        self.assertEqual(got((P, 1), (J, 0)), ([], [(2, "held", 0)]))
        self.assertEqual(got((P, 1), (J, 0), (P, 0))[0], [(1, 3)])
        self.assertEqual(got((P, 1), (J, 1), (P, 0), (J, 0))[0], [(2, 4), (1, 3)])
        self.assertEqual(got((J, 0), (P, 1)), ([], [(1, "held", 0)]))                          # jest's pass did not break
        self.assertEqual(got((J, 0), (J, 1), (P, 0)), ([], [(3, "held", 0), (1, "broke", 2)]))
        # one side without a tool: as before
        self.assertEqual(got((P, 1), ("", 0))[0], [(1, 2)])
        self.assertEqual(got(("", 1), (J, 0))[0], [(1, 2)])
        self.assertEqual(got((P, 0), ("", 1)), ([], [(1, "broke", 2)]))
        self.assertEqual(got((P, 1), (J, 1), ("", 0), (P, 0))[0], [(2, 3)])                    # one pair, and nothing is left open
        # both tools broke a pass that names none: refixed when both passed
        self.assertEqual(got(("", 0), (P, 1), (J, 1), (P, 0))[1][-1], (1, "broke", 2))
        self.assertEqual(got(("", 0), (P, 1), (J, 1), (P, 0), (J, 0))[1][-1], (1, "refixed", 2))

    def test_hook_modes_pair_per_kind(self):
        rows = [_row(1, "hook-test", 1, steps=[("test", 1)]), _row(2, "hook-build", 0, steps=[("build", 0)])]
        self.assertEqual(TR.trail(_newest_first(*rows), "/r", git=False)["fixes"], [])
        rows.append(_row(3, "hook-test", 0, steps=[("test", 0)]))
        fx = TR.trail(_newest_first(*rows), "/r", git=False)["fixes"]
        self.assertEqual([(f["mode"], f["fail"]["ts"], f["pass"]["ts"], f["flipped"]) for f in fx], [("hook-test", 1, 3, ["test"])])

    def test_flipped_and_still(self):
        f = _row(1, "full", 1, steps=[("py", 0), ("tests", 1), ("leak", 1), ("old", 0)])
        p = _row(2, "full", 0, steps=[("py", 0), ("tests", 0), ("leak", 1), ("screen", 0)])
        fx = TR.trail(_newest_first(f, p), "/r", git=False)["fixes"][0]
        self.assertEqual(fx["flipped"], ["tests"])
        self.assertEqual(fx["still"], ["leak"])                  # old/screen ran in one run only: not «still»

    def test_broke_then_refixed(self):
        rows = [_row(1, "fast", 0, steps=[("tests", 0), ("lint", 0)]), _row(2, "full", 1),
                _row(3, "fast", 1, steps=[("lint", 1)])]
        h = TR.trail(_newest_first(*rows), "/r", git=False)["held"]
        self.assertEqual((h[0]["state"], h[0]["steps"], h[0]["at"]), ("broke", ["lint"], 3))
        h = TR.trail(_newest_first(*(rows + [_row(4, "fast", 0)])), "/r", git=False)["held"]
        self.assertEqual([x["state"] for x in h], ["held", "refixed"])

    def test_dirty_fail_does_not_break_clean_pass(self):
        p = _row(1, "full", 0, steps=[("screen", 0)])
        dirty = _row(2, "full", 1, dirty=True, steps=[("screen", 1)])
        h = TR.trail(_newest_first(p, dirty), "/r", git=False)["held"][0]
        self.assertEqual((h["state"], h["steps"], h["at"]), ("held", [], 0))
        h = TR.trail(_newest_first(p, dirty, _row(3, "full", 1, steps=[("screen", 1)])), "/r", git=False)["held"][0]
        self.assertEqual((h["state"], h["steps"], h["at"]), ("broke", ["screen"], 3))   # a clean FAIL still breaks it

    def test_dirty_fail_after_broke_keeps_refix(self):
        rows = [_row(1, "full", 0, steps=[("screen", 0)]), _row(2, "full", 1, steps=[("screen", 1)]),
                _row(3, "full", 0, steps=[("screen", 0)]), _row(4, "full", 1, dirty=True, steps=[("screen", 1)])]
        h = TR.trail(_newest_first(*rows), "/r", git=False)["held"]
        self.assertEqual([x["state"] for x in h], ["held", "refixed"])

    def test_a8_unknown_worktree_is_unchecked(self):
        # dirty null = git gave no answer at record time: not clean, and its red breaks nothing; a missing key reads clean
        self.git.reverted = {"aaaa111"}
        h = TR.trail([_row(1, "fast", 0, dirty=None)], "/r")["held"][0]
        self.assertEqual((h["state"], h["dirty"]), ("unchecked", None))
        h = TR.trail(_newest_first(_row(1, "full", 0), _row(2, "full", 1, dirty=None)), "/r", git=False)["held"][0]
        self.assertEqual(h["state"], "held")
        old = _row(2, "full", 1)
        del old["dirty"]
        self.assertEqual(TR.trail(_newest_first(_row(1, "full", 0), old), "/r", git=False)["held"][0]["state"], "broke")
        fx = TR.trail(_newest_first(_row(1, "x", 1, head="bbbb222"), _row(2, "x", 0, head="cccc333", dirty=None)), "/r")["fixes"][0]
        self.assertIsNone(fx["commits"])

    def test_a4_landed(self):
        self.git.gone, self.git.reverted = {"aaaa111"}, {"bbbb222"}
        self.assertEqual(TR.landed("/r", ["aaaa111", "bbbb222", "cccc333", HEAD]),
                         {"aaaa111": "gone", "bbbb222": "reverted", "cccc333": "held", HEAD: "held"})
        n = len(self.git.calls)
        self.assertEqual((TR.landed("/r", []), TR.landed("/r", ["cccc333"], git=False)), ({}, {"cccc333": "unchecked"}))
        self.assertEqual(len(self.git.calls), n)
        TR._git = FakeGit(fail=True)
        self.assertEqual(TR.landed("/r", ["cccc333"]), {"cccc333": "unchecked"})

    def test_long_history_after_pass(self):
        # a rollback right after the PASS is the last log line; a cut list without a hit is unknown, never «held»
        n, at = 60, [None]

        def git(repo, args):
            if args[0] != "log":
                return self.git(repo, args)
            trees = ["2" * 40] * n
            if at[0] is not None:
                trees[at[0]] = "1" * 40
            return 0, "".join("%s\t%s\n" % ("9" * 40, t) for t in trees[:int(args[args.index("-n") + 1])])
        TR._git = git
        for hit, cap, want in ((n - 1, TR.TR_LOG_MAX, "reverted"), (None, TR.TR_LOG_MAX, "held"), (None, n, "held"),
                               (n - 1, n - 1, "reverted"), (n - 1, 50, "unchecked"), (None, 50, "unchecked")):
            at[0] = hit
            TR._TR_CACHE.clear()
            with mock.patch.object(TR, "TR_LOG_MAX", cap):
                self.assertEqual(TR.landed("/r", ["cccc333"]), {"cccc333": want}, (hit, cap))
                self.assertEqual(TR.states([_row(1, "fast", 0, head="cccc333")], "/r", 0)[0]["state"], want, (hit, cap))

    def test_non_overlapping_fail_holds(self):
        rows = [_row(1, "fast", 0, steps=[("tests", 0)]), _row(2, "fast", 1, steps=[("lint", 1)])]
        self.assertEqual(TR.trail(_newest_first(*rows), "/r", git=False)["held"][0]["state"], "held")

    def test_dirty_unchecked_without_git(self):
        h = TR.trail([_row(1, "fast", 0, dirty=True)], "/r")["held"][0]
        self.assertEqual((h["state"], h["git"]), ("unchecked", False))
        self.assertEqual([c for c in self.git.calls if c[0] != "rev-parse" or c[-1] != "HEAD"], [])

    def test_git_gone_reverted_held(self):
        self.git.gone, self.git.reverted = {"aaaa111"}, {"bbbb222"}
        rows = [_row(1, "a", 0, head="aaaa111"), _row(2, "b", 0, head="bbbb222"), _row(3, "c", 0, head="cccc333"),
                _row(4, "d", 0, head=HEAD[:7])]
        h = TR.trail(_newest_first(*rows), "/r")["held"]
        self.assertEqual([(x["head"], x["state"], x["git"]) for x in h],
                         [(HEAD[:7], "held", True), ("cccc333", "held", True), ("bbbb222", "reverted", True),
                          ("aaaa111", "gone", True)])
        for c in self.git.calls:   # hash-only formats
            self.assertFalse(any("%s" in a or a == "--stat" for a in c), c)

    def test_git_error_evidence_only(self):
        TR._git = FakeGit(fail=True)
        t = TR.trail(_newest_first(_row(1, "fast", 1, head="aaaa111"), _row(2, "fast", 0, head="bbbb222")), "/r")
        self.assertEqual((t["held"][0]["state"], t["held"][0]["git"], t["fixes"][0]["commits"]), ("held", False, None))
        self.assertEqual(TR._TR_CACHE, {})

    def test_caps_and_spawn_budget(self):
        rows = []
        for i in range(8):
            rows += [_row(10 * i + 1, "m%d" % i, 1, head="%04x" % (i + 1)), _row(10 * i + 2, "m%d" % i, 0, head="%04x" % (i + 100))]
        t = TR.trail(_newest_first(*rows), "/r")
        self.assertEqual((len(t["fixes"]), len(t["held"])), (5, 5))
        self.assertEqual(t["held"][0]["ts"], 72)
        self.assertLessEqual(len(self.git.calls), TR.TR_SPAWN_MAX)

    def test_junk_ignored(self):
        rows = [None, "x", {"kind": "red", "ts": 5, "mode": "fast", "rc": 0}, {"kind": "check", "ts": 0, "mode": "fast", "rc": 0},
                {"kind": "check", "ts": 3, "mode": "BAD MODE", "rc": 0}, {"kind": "check", "ts": 4, "mode": "fast", "rc": True},
                _row(2, "fast", 0, head="<b>")]
        h = TR.trail(rows, "/r", git=False)["held"]
        self.assertEqual([(x["ts"], x["head"]) for x in h], [(2, "")])
        self.assertEqual(TR.trail("nope", "/r"), {"fixes": [], "held": []})

    def test_cache_second_call_no_git(self):
        rows = _newest_first(_row(1, "fast", 1, head="aaaa111"), _row(2, "fast", 0, head="bbbb222"))
        first = TR.trail(rows, "/r")
        n = len(self.git.calls)
        self.assertGreater(n, 0)
        self.assertEqual(TR.trail(rows, "/r"), first)
        self.assertEqual(len(self.git.calls), n)


INC_KEYS = ["at", "commits", "cp", "fail", "flipped", "mode", "pass", "state", "still"]


class ReportTest(unittest.TestCase):
    """report(): the Harness tab's numbers (R1), incident cards (R2) and per-checkpoint split (R4)."""

    setUp, tearDown = TrailTest.setUp, TrailTest.tearDown

    def _fixture(self):
        # three FAIL->PASS pairs: fast kept at HEAD, full reverted later, hook-test kept (other cp); one quiet fast PASS
        return _newest_first(
            _row(1, "fast", 1, head="aaaa111", steps=[("tests", 1), ("lint", 0)]),
            _row(2, "fast", 0, head="bbbb222", steps=[("tests", 0), ("lint", 0)]),
            _row(3, "full", 1, head="cccc333", steps=[("tests", 1), ("leak", 1)]),
            _row(4, "full", 0, head="dddd444", steps=[("tests", 0), ("leak", 1)]),
            _row(5, "hook-test", 1, head="eeee555", steps=[("test", 1)]),
            _row(6, "hook-test", 0, head=HEAD[:7], steps=[("test", 0)]),
            _row(7, "fast", 0, head=HEAD[:7]))

    def test_r1_counts_match_pairs_and_states(self):
        self.git.reverted = {"dddd444"}
        rows = self._fixture()
        rep = TR.report(rows, "/r")
        pairs = TR._pairs(sorted((TR._norm(r) for r in rows), key=lambda r: r["ts"]))
        self.assertEqual(rep["counts"]["caught"], len(pairs))
        self.assertEqual(rep["counts"], {"caught": 3, "held": 2, "again": 0, "reverted": 1, "gone": 0, "unchecked": 0, "checked": 3})
        self.assertEqual(rep["counts"]["held"], sum(1 for x in rep["incidents"] if x["state"] == "held"))
        self.assertEqual(rep["since"], 1)

    def test_r2_newest_first_with_rc_and_failed(self):
        rep = TR.report(self._fixture(), "/r")
        inc = rep["incidents"]
        self.assertEqual([(x["fail"]["ts"], x["pass"]["ts"]) for x in inc], [(5, 6), (3, 4), (1, 2)])
        self.assertEqual(sorted(inc[0]), INC_KEYS)
        self.assertEqual(sorted(inc[1]["fail"]), ["dirty", "failed", "head", "rc", "ts"])
        self.assertEqual(sorted(inc[1]["pass"]), ["dirty", "head", "ts"])
        self.assertEqual((inc[1]["fail"]["rc"], inc[1]["fail"]["failed"], inc[1]["commits"]), (1, 2, 3))
        self.assertEqual((inc[1]["flipped"], inc[1]["still"]), (["tests"], ["leak"]))

    def test_r2_cap_20_and_checked(self):
        rows = []
        for i in range(25):
            rows += [_row(10 * i + 1, "m%d" % i, 1, head="%04x" % (i + 1)), _row(10 * i + 2, "m%d" % i, 0, head="%04x" % (i + 100))]
        TR._git = FakeGit(fail=True)   # git down: nothing resolved, nothing called «held», not cached
        rep = TR.report(_newest_first(*rows), "/r")
        self.assertEqual((rep["counts"]["caught"], len(rep["incidents"])), (25, TR.TR_INC_MAX))
        self.assertEqual(rep["incidents"][0]["pass"]["ts"], 242)
        self.assertEqual((rep["counts"]["held"], rep["counts"]["checked"]), (0, 0))
        self.assertEqual(set(x["state"] for x in rep["incidents"]), {"unchecked"})
        self.assertEqual([k for k in TR._TR_CACHE if k[0] == "report"], [])

    def test_r2_budget_and_cache(self):
        rows = []
        for i in range(25):
            rows += [_row(10 * i + 1, "m%d" % i, 1, head="%04x" % (i + 1)), _row(10 * i + 2, "m%d" % i, 0, head="%04x" % (i + 100))]
        rows = _newest_first(*rows)
        first = TR.report(rows, "/r")
        n = len(self.git.calls)
        self.assertLessEqual(n, 1 + (TR.TR_STATES_GIT + 1) * TR.TR_INC_MAX)
        self.assertEqual(first["counts"]["checked"], TR.TR_INC_MAX)   # the budget resolves every incident
        self.assertEqual(TR.report(rows, "/r"), first)
        self.assertEqual(len(self.git.calls), n)

    def _dirty_pair(self):
        return _newest_first(_row(1, "fast", 1), _row(2, "fast", 0, dirty=True))

    def _state(self, **kw):
        return TR.report(self._dirty_pair(), "/r", **kw)["incidents"][0]["state"]

    def test_dirty_pass_takes_its_landing_commit(self):
        """A PASS with uncommitted changes is judged by the commit it landed in; broke / refixed from evidence still win."""
        land = lambda: {2.0: "c" * 40}
        self.assertEqual(self._state(land=land, land_key=1), "held")
        self.git.reverted = {"c" * 40}
        self.assertEqual(self._state(land=land, land_key=2), "reverted")
        self.assertEqual(self._state(land=lambda: {}, land_key=3), "unchecked")   # nothing landed in its run
        self.assertEqual(self._state(land_key=4), "unchecked")
        rows = _newest_first(_row(1, "fast", 1), _row(2, "fast", 0, dirty=None))
        self.assertEqual(TR.report(rows, "/r", land=land, land_key=5)["incidents"][0]["state"], "unchecked")   # git status unknown
        rows = _newest_first(*(self._dirty_pair() + [_row(3, "fast", 1)]))
        self.assertEqual(TR.report(rows, "/r", land=land, land_key=6)["incidents"][0]["state"], "broke")

    def test_landing_git_miss_not_cached(self):
        self.assertEqual(self._state(land=lambda: None), "unchecked")        # the log did not answer
        self.assertEqual([k for k in TR._TR_CACHE if k[0] == "report"], [])
        ok, TR._git = TR._git, lambda repo, args: None if args[0] == "merge-base" else self.git(repo, args)
        self.assertEqual(self._state(land=lambda: {2.0: "c" * 40}), "unchecked")
        self.assertEqual([k for k in TR._TR_CACHE if k[0] == "report"], [])
        TR._git = ok
        self.assertEqual(self._state(land=lambda: {2.0: "c" * 40}), "held")

    def test_landing_map_only_on_a_miss(self):
        calls = []
        land = lambda: calls.append(1) or ({2.0: "c" * 40} if len(calls) > 1 else {})
        self.assertEqual(self._state(land=land, land_key=(1,)), "unchecked")
        self.assertEqual(self._state(land=land, land_key=(1,)), "unchecked")
        self.assertEqual(len(calls), 1)
        self.assertEqual(self._state(land=land, land_key=(1, 2)), "held")    # the run's ledger row arrived later
        self._state(land=land, land_key=9, git=False)
        self.assertEqual(len(calls), 2)                                      # demo never asks
        TR.report(_newest_first(_row(1, "fast", 1), _row(2, "fast", 0)), "/r2", land=land)
        self.assertEqual(len(calls), 2)                                      # no dirty PASS, no log

    def test_r4_checkpoint_split(self):
        rep = TR.report(self._fixture(), "/r", git=False)
        self.assertEqual(rep["checkpoints"], {"fast": {"runs": 3, "caught": 1, "listed": 1}, "full": {"runs": 2, "caught": 1, "listed": 1},
                                              "other": {"runs": 2, "caught": 1, "listed": 1},
                                              "ci": {"runs": 0, "caught": 0, "listed": 0, "streak": 0}})
        self.assertEqual([x["cp"] for x in rep["incidents"]], ["other", "full", "fast"])
        self.assertEqual(self.git.calls, [])

    def test_r4_listed_vs_caught_past_cap(self):
        rows = []
        for i in range(5):   # five older full pairs, then 20 newer fast pairs fill every incident slot
            rows += [_row(i * 10 + 1, "full", 1, head="%04x" % (i + 1)), _row(i * 10 + 2, "full", 0, head="%04x" % (i + 50))]
        for i in range(20):
            rows += [_row(1000 + i * 10 + 1, "m%d" % i, 1, head="%04x" % (i + 100)),
                     _row(1000 + i * 10 + 2, "m%d" % i, 0, head="%04x" % (i + 200))]
        rep = TR.report(_newest_first(*rows), "/r", git=False)
        self.assertEqual(rep["counts"]["caught"], 25)
        self.assertEqual(rep["checkpoints"]["full"], {"runs": 10, "caught": 5, "listed": 0})
        self.assertEqual(rep["checkpoints"]["other"], {"runs": 40, "caught": 20, "listed": 20})
        self.assertEqual(sum(c["listed"] for c in rep["checkpoints"].values()), len(rep["incidents"]))

    def test_r2_no_failure_count_is_none(self):
        f = _row(1, "hook-test", 1, steps=[("test", 1)])
        f["steps"][0]["failed"] = 0   # ev_hook rows: rc only, failed always 0
        inc = TR.report(_newest_first(f, _row(2, "hook-test", 0, steps=[("test", 0)])), "/r", git=False)["incidents"][0]
        self.assertEqual((inc["fail"]["rc"], inc["fail"]["failed"]), (1, None))

    def test_r1_every_state_counted_once(self):
        self.git.gone, self.git.reverted = {"bbbb222"}, {"dddd444"}
        rows = [_row(1, "a", 1, head="aaaa111"), _row(2, "a", 0, head="bbbb222"),                          # gone
                _row(3, "b", 1, head="cccc333"), _row(4, "b", 0, head="dddd444"),                          # reverted
                _row(5, "c", 1), _row(6, "c", 0), _row(7, "c", 1),                                         # broke
                _row(8, "d", 1), _row(9, "d", 0), _row(10, "d", 1), _row(11, "d", 0, head=HEAD[:7]),       # refixed + held
                _row(12, "e", 1), _row(13, "e", 0, dirty=True)]                                            # unchecked
        rep = TR.report(_newest_first(*rows), "/r")
        c = rep["counts"]
        self.assertEqual((c["held"], c["again"], c["reverted"], c["gone"], c["unchecked"]), (1, 2, 1, 1, 1))
        self.assertEqual(c["held"] + c["again"] + c["reverted"] + c["gone"] + c["unchecked"], len(rep["incidents"]))
        self.assertEqual(c["checked"], len(rep["incidents"]) - c["unchecked"])

    def test_r1_incident_fail_ts_is_row_ts(self):
        # the stage card link joins on the evidence row «mode|ts»: an int row ts must compare equal to the incident's fail ts
        rows = _newest_first(_row(1700000000, "fast", 1), _row(1700000005, "fast", 1), _row(1700000009.5, "fast", 0))
        inc = TR.report(rows, "/r", git=False)["incidents"][0]
        self.assertEqual((inc["mode"], inc["fail"]["ts"], inc["pass"]["ts"]), ("fast", 1700000005, 1700000009.5))
        self.assertIsInstance(inc["fail"]["ts"], float)   # ⚠float in JSON: the JS side compares with Number(), not strings

    def test_r3_quiet_checkpoint_has_runs_not_catches(self):
        rep = TR.report(_newest_first(_row(1, "full", 0), _row(2, "full", 0)), "/r", git=False)
        self.assertEqual((rep["checkpoints"]["full"], rep["incidents"]), ({"runs": 2, "caught": 0, "listed": 0}, []))

    def test_empty_and_junk(self):
        rep = TR.report("nope", "/r")
        self.assertEqual(rep["counts"], {"caught": 0, "held": 0, "again": 0, "reverted": 0, "gone": 0, "unchecked": 0, "checked": 0})
        self.assertEqual((rep["incidents"], rep["since"]), ([], 0))

    def test_rule1_key_whitelist(self):
        rows = self._fixture()
        for r in rows:
            r.update(subject="secret subject", files=["/secret/path.py"], cwd="/secret")
            r["steps"][0]["out"] = "secret output"
        rep = TR.report(rows, "/r")
        self.assertNotIn("secret", repr(rep))
        self.assertEqual(sorted(rep), ["checkpoints", "counts", "incidents", "since"])
        for x in rep["incidents"]:
            self.assertEqual(sorted(x), INC_KEYS)
        for c in self.git.calls:   # hash-only formats
            self.assertFalse(any("%s" in a or a == "--stat" for a in c), c)



def _ci(ts, rc, head="aaaa111"):
    return {"kind": "ci", "ts": ts, "mode": "ci", "head": head, "dirty": False, "rc": rc, "steps": []}


class CiTest(unittest.TestCase):
    """CI rows (ev_hook `gh run watch --exit-status`): checkpoint counts, red->green incident, streak."""

    setUp, tearDown = TrailTest.setUp, TrailTest.tearDown

    def test_runs_caught_and_one_incident(self):
        rows = _newest_first(_ci(1, 1, "aaaa111"), _ci(2, 1, "bbbb222"), _ci(3, 0, "cccc333"), _ci(4, 0, "dddd444"))
        rep = TR.report(rows, "/r", git=False)
        self.assertEqual(rep["checkpoints"]["ci"], {"runs": 4, "caught": 2, "listed": 2, "streak": 2})
        self.assertEqual(len(rep["incidents"]), 1)
        inc = rep["incidents"][0]
        self.assertEqual((inc["cp"], inc["mode"], inc["fail"]["head"], inc["pass"]["head"]), ("ci", "ci", "bbbb222", "cccc333"))
        self.assertEqual(inc["flipped"], ["ci"])

    def test_no_false_older_catch(self):
        for rows, caught in (((_ci(1, 1), _ci(2, 1), _ci(3, 0)), 2), ((_ci(1, 1),), 1)):
            cp = TR.report(_newest_first(*rows), "/r", git=False)["checkpoints"]["ci"]
            self.assertEqual((cp["caught"], cp["caught"] - cp["listed"]), (caught, 0))

    def test_streak(self):
        st = lambda *rs: TR.report(_newest_first(*rs), "/r", git=False)["checkpoints"]["ci"]["streak"]
        self.assertEqual(st(_ci(1, 1), _ci(2, 0), _ci(3, 0), _ci(4, 0)), 3)
        self.assertEqual(st(_ci(1, 0), _ci(2, 0), _ci(3, 1)), 0)   # newest red resets
        self.assertEqual(st(*[_ci(i, 0) for i in range(1, 9)]), TR.TR_CI_STREAK)
        self.assertEqual(st(_ci(1, 0), _row(2, "fast", 1)), 1)     # check rows do not cut the CI streak

    def test_zeros_without_ci_and_check_split_unchanged(self):
        rep = TR.report(_newest_first(_row(1, "fast", 1), _row(2, "fast", 0), _row(3, "full", 0)), "/r", git=False)
        self.assertEqual(rep["checkpoints"]["ci"], {"runs": 0, "caught": 0, "listed": 0, "streak": 0})
        self.assertEqual(TR.report([], "/r")["checkpoints"]["ci"], {"runs": 0, "caught": 0, "listed": 0, "streak": 0})
        mixed = TR.report(_newest_first(_row(1, "fast", 1), _row(2, "fast", 0), _row(3, "full", 0), _ci(4, 1), _ci(5, 0)), "/r", git=False)
        for k in ("fast", "full", "other"):
            self.assertEqual(mixed["checkpoints"][k], rep["checkpoints"][k], k)

    def test_trail_and_states_ignore_ci(self):
        rows = _newest_first(_ci(1, 1), _ci(2, 0))
        self.assertEqual(TR.trail(rows, "/r", git=False), {"fixes": [], "held": []})
        self.assertEqual(TR.states(rows, "/r", 0, git=False), [])


if __name__ == "__main__":
    unittest.main()
