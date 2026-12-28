"""Harness «흐름» (chouette/harness_flow.py): tmp plmark dir, fixture rows; `HF_DIR`, `_diff`, `_now` patched — no git, no clock."""
import json
import os
import shutil
import tempfile
import unittest

from tests._load import load, chouette

load()
HF = chouette("harness_flow")
OC = chouette("pl_outcome")
ST = chouette("pl_outcome_store")
NOW = 1_800_000_000.0
KEYS = ["req", "guard", "edit", "gate", "review", "commit", "keep"]


def _row(ts, mode, rc, head="aaaa111", dirty=False):
    return {"kind": "check", "ts": ts, "mode": mode, "head": head, "dirty": dirty, "rc": rc,
            "steps": [{"name": "tests", "rc": rc, "n": 10, "failed": int(rc != 0), "secs": 1.0}]}


def _run(proj, t0, t1, end=0.0, st=None, lb=None):
    return {"proj": proj, "t0": t0, "t1": t1, "end": end, "cur": "", "cwd": "/secret/cwd", "loops": {"x": 1},
            "st": st if st is not None else {"구현": {"s": "done", "t0": t0, "t1": t1, "n": 1}}, "lb": lb or []}


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hf-")
        self.plm = os.path.join(self.tmp, "plmark")
        self.repo = os.path.realpath(os.path.join(self.tmp, "repo"))
        os.makedirs(os.path.join(self.repo, ".git"))
        os.makedirs(os.path.join(self.repo, "sub"))
        os.makedirs(self.plm)
        self.calls = []
        self.old = (HF.HF_DIR, HF._diff, HF._now)
        self.old_eval, ST.OC_EVAL_DIR = ST.OC_EVAL_DIR, os.path.join(self.tmp, "eval")
        HF.HF_DIR, HF._now = self.plm, (lambda: NOW)
        HF._diff = self._fake_diff
        HF._HF_CACHE.clear()

    def tearDown(self):
        HF.HF_DIR, HF._diff, HF._now = self.old
        ST.OC_EVAL_DIR = self.old_eval
        HF._HF_CACHE.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _fake_diff(self, repo, a, b):
        self.calls.append((repo, a, b))
        return [{"path": "src/a.py", "add": 3, "del": 1}], 1, 2

    def _write(self, sid, runs, mtime=NOW):
        fp = os.path.join(self.plm, sid + ".runs.json")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(runs if isinstance(runs, str) else json.dumps({"v": 1, "runs": runs}))
        os.utime(fp, (mtime, mtime))

    def _nodes(self, fl):
        return dict((n["k"], n) for n in fl["nodes"])

    def test_newer_files_of_other_projects_hide_nothing(self):
        for i in range(60):
            self._write("%08x9999" % i, {"other": _run("/elsewhere", NOW - 900, NOW - 50)}, NOW - i)
        self._write("aaaaaaaa1111", {"mine": _run(self.repo, NOW - 90000, NOW - 80000)}, NOW - 80000)
        self.assertEqual([r["name"] for r in HF.runs(self.repo)], ["mine"])

    def test_filter_by_proj_and_git_root(self):
        self._write("aaaaaaaa1111", {"mine": _run(self.repo, NOW - 900, NOW - 100), "other": _run("/elsewhere", NOW - 900, NOW - 50)})
        self._write("bbbbbbbb2222", {"sub-run": _run(os.path.join(self.repo, "sub"), NOW - 800, NOW - 90)})
        out = HF.flow(os.path.join(self.repo, "sub"), [], {})
        self.assertEqual([f["name"] for f in out], ["sub-run", "mine"])   # newest t1 first; root run kept for a subdir proj
        self.assertEqual(out[0]["src"], "plrun")
        self.assertEqual(sorted(out[0]), ["end", "floor", "id", "name", "nodes", "sid8", "src", "t0", "t1"])
        self.assertNotIn("secret", json.dumps(out))

    def test_window_edges_and_nodes(self):
        t0, end = NOW - 1000, NOW - 200
        st = {"설계": {"s": "skip", "t0": t0, "t1": t0, "n": 0}, "구현": {"s": "done", "t0": t0, "t1": end, "n": 2},
              "Review": {"s": "done", "t0": end - 50, "t1": end, "n": 1}}
        lb = [{"f": "Review", "g": "구현", "n": 2, "t": t0 + 10}]
        self._write("aaaaaaaa1111", {"chg": _run(self.repo, t0, end, end, st, lb)})
        rows = [_row(end + 61, "full", 0, "ffff999"),             # past +60
                _row(end + 60, "full", 0, "cccc333"),             # PASS on the edge
                _row(t0 + 100, "full", 1, "bbbb222", dirty=True),
                _row(t0 - 5, "fast", 0, "bbbb222"),               # on the -5 edge
                _row(t0 - 6, "full", 0, "aaaa111")]               # before: base head
        trail = {"held": [{"mode": "full", "head": "cccc333", "state": "broke", "ts": end + 60}]}
        n = self._nodes(HF.flow(self.repo, rows, trail)[0])
        self.assertEqual([x["k"] for x in HF.flow(self.repo, rows, trail)[0]["nodes"]], KEYS)
        for x in n.values():
            self.assertEqual(sorted(x), ["k", "rec", "st", "v", "why"])
            self.assertIn(x["st"], HF.HF_ST)
        self.assertEqual(n["gate"]["v"]["rows"], 3)
        self.assertTrue(n["gate"]["v"]["r2g"])
        self.assertEqual(n["gate"]["st"], "ok")
        self.assertIsNone(n["guard"]["v"]["deny"])
        self.assertEqual((n["guard"]["v"]["skip"], n["guard"]["v"]["loop"]), (1, 2))
        self.assertEqual(n["guard"]["rec"][0], {"k": "skip", "title": "설계"})
        self.assertEqual(n["review"]["v"], {"o": "done", "n": 1, "back": 2})
        self.assertEqual((n["edit"]["v"]["from"], n["edit"]["v"]["to"], n["edit"]["v"]["files"]), ("aaaa111", "cccc333", 1))
        self.assertEqual(self.calls, [(self.repo, "aaaa111", "cccc333")])
        self.assertEqual(n["commit"]["v"], {"head": "cccc333", "dirty": False})
        self.assertEqual((n["keep"]["st"], n["keep"]["v"]["state"]), ("ng", "broke"))
        self.assertEqual(n["req"]["st"], "ok")

    def test_gate_per_runner(self):   # R2
        t0 = NOW - 1000
        self._write("aaaaaaaa1111", {"chg": _run(self.repo, t0, NOW - 100, NOW - 100)})

        def got(*rows):
            ev = []
            for i, (tool, rc) in enumerate(rows):
                r = _row(t0 + i + 1, "hook-test", rc)
                r["steps"][0].update({"runner": tool} if tool else {})
                ev.insert(0, r)
            g = self._nodes(HF.flow(self.repo, ev, {})[0])["gate"]
            self.assertEqual(g["v"]["rows"], len(rows))
            return g["st"], g["v"]["r2g"], [(s.get("runner", ""), s["rc"]) for s in g["v"]["steps"]]
        P, J = "pytest", "jest"
        self.assertEqual(got((P, 1), (J, 0)), ("ng", False, [(P, 1), (J, 0)]))
        self.assertEqual(got((P, 1), (J, 0), (P, 0)), ("ok", True, [(P, 0), (J, 0)]))
        self.assertEqual(got((P, 1), ("", 0)), ("ok", True, [("", 0)]))
        self.assertEqual(got(("", 1), (J, 0)), ("ok", True, [(J, 0)]))
        self.assertEqual(got((P, 0), ("", 1)), ("ng", False, [("", 1)]))
        self.assertEqual(got((P, 1), ("", 1), (J, 0))[:2], ("ng", True))      # the red without a tool does not hide pytest's
        self.assertEqual(got(("npm run x", 1), (J, 0)), ("ok", True, [(J, 0)]))   # not a word of the list: not known

    def test_unknown_dirty_is_not_clean(self):
        t0 = NOW - 1000
        self._write("aaaaaaaa1111", {"chg": _run(self.repo, t0, NOW - 100, NOW - 100)})
        old = _row(t0 + 10, "full", 0, "bbbb222")
        del old["dirty"]
        for row, want in ((_row(t0 + 10, "full", 0, "bbbb222", dirty=None), (None, "none", "pending")), (old, (False, "ok", ""))):
            n = self._nodes(HF.flow(self.repo, [row], {})[0])
            self.assertEqual((n["commit"]["v"]["dirty"], n["commit"]["st"], n["keep"]["why"]), want)

    def test_commit_out_of_history_is_neutral(self):
        self._write("aaaaaaaa1111", {"chg": _run(self.repo, NOW - 1000, NOW - 100, NOW - 100)})
        for state, st in (("gone", "none"), ("reverted", "ng"), ("held", "ok")):
            trail = {"held": [{"mode": "full", "head": "bbbb222", "state": state}]}
            k = self._nodes(HF.flow(self.repo, [_row(NOW - 500, "full", 0, "bbbb222")], trail)[0])["keep"]
            self.assertEqual((k["st"], k["v"]["state"], k["why"]), (st, state, ""))

    def test_no_review_no_keep_open_run(self):
        self._write("aaaaaaaa1111", {"chg": _run(self.repo, NOW - 500, NOW - 10)})
        n = self._nodes(HF.flow(self.repo, [_row(NOW - 100, "fast", 1)], {"held": []})[0])
        self.assertEqual((n["review"]["st"], n["review"]["v"]), ("none", None))
        self.assertIsNone(n["keep"]["v"])
        self.assertEqual((n["req"]["st"], n["gate"]["st"]), ("run", "ng"))
        self.assertFalse(n["gate"]["v"]["r2g"])
        self.assertIsNone(n["edit"]["v"]["files"])   # no base head before the window

    def test_idle_open_run_closes_on_view(self):
        old_t1 = NOW - HF.pl_runs.PLR_OPEN_S - 60
        self._write("aaaaaaaa1111", {"idle": _run(self.repo, old_t1 - 500, old_t1), "fresh": _run(self.repo, NOW - 500, NOW - 10)})
        out = dict((f["name"], f) for f in HF.flow(self.repo, [_row(old_t1 - 100, "full", 0)], {}))
        n = self._nodes(out["idle"])
        self.assertEqual((out["idle"]["end"], n["req"]["st"], n["gate"]["why"], n["commit"]["why"]), (old_t1, "ok", "", ""))
        self.assertEqual((out["fresh"]["end"], self._nodes(out["fresh"])["req"]["st"]), (0, "run"))
        with open(os.path.join(self.plm, "aaaaaaaa1111.runs.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["runs"]["idle"]["end"], 0.0)   # display only

    def test_guard_deny_count_and_log(self):
        r = _run(self.repo, NOW - 500, NOW - 10)
        r["deny"], r["dl"] = 3, [{"t": NOW - 300, "title": "검증", "c": "jump", "x": "secret"},
                                 {"t": NOW - 200, "title": "", "c": "evil<code>"},
                                 {"t": NOW - 100, "title": "구현", "c": "agent"}]
        z = _run(self.repo, NOW - 600, NOW - 20)
        z["deny"], z["dl"] = 0, []
        self._write("aaaaaaaa1111", {"chg": r, "zero": z, "old": _run(self.repo, NOW - 700, NOW - 30)})
        out = dict((f["name"], self._nodes(f)["guard"]) for f in HF.flow(self.repo, [], {}))
        g = out["chg"]
        self.assertEqual((g["st"], g["v"]["deny"]), ("ok", 3))
        self.assertEqual(g["rec"][:2], [{"k": "deny", "ts": NOW - 100, "code": "agent", "title": "구현"},
                                        {"k": "deny", "ts": NOW - 300, "code": "jump", "title": "검증"}])
        self.assertEqual((out["zero"]["st"], out["zero"]["v"]["deny"]), ("ok", 0))
        self.assertEqual((out["old"]["st"], out["old"]["v"]["deny"]), ("none", None))   # pre-field run: no count, never 0
        self.assertNotIn("secret", json.dumps(g))
        self.assertNotIn("evil", json.dumps(g))

    def test_evidence_fallback(self):
        rows = [_row(NOW - 100, "full", 0, "bbbb222"), _row(NOW - 3000, "full", 1, "bbbb222"), _row(NOW - 9000, "full", 0, "aaaa111")]
        out = HF.flow(self.repo, rows, {})
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["src"], out[0]["id"]), ("evidence", "evidence"))
        n = self._nodes(out[0])
        self.assertEqual(n["gate"]["v"]["rows"], 2)
        self.assertTrue(n["gate"]["v"]["r2g"])
        self.assertIsNone(n["guard"]["v"])
        self.assertEqual(HF.flow(self.repo, [], {}), [])

    def test_cap_junk_and_stale(self):
        for i in range(8):
            self._write("cccccccc%04d" % i, {"r%d" % i: _run(self.repo, NOW - 900, NOW - 100 - i)})
        self._write("dddddddd0000", "{not json")
        self._write("eeeeeeee0000", {"old": _run(self.repo, NOW - HF.HF_KEEP_S - 900, NOW - HF.HF_KEEP_S - 1)})
        self._write("ffffffff0000", {"BAD NAME": _run(self.repo, NOW - 900, NOW - 1), "ok-run": "junk"})
        out = HF.flow(self.repo, [], {})
        self.assertEqual([f["name"] for f in out], ["r0", "r1", "r2", "r3", "r4", "r5"])

    def test_diff_budget_and_cache(self):
        runs = {}
        for i in range(5):
            runs["r%d" % i] = _run(self.repo, NOW - 1000 * (i + 1), NOW - 1000 * i - 500, NOW - 1000 * i - 500)
        self._write("aaaaaaaa1111", runs)
        rows = [_row(NOW - 1000 * i - 600, "full", 0, "%04x111" % (i + 1)) for i in range(6)]
        HF.flow(self.repo, rows, {})
        self.assertEqual(len(self.calls), HF.HF_DIFF_MAX)
        HF.flow(self.repo, rows, {})
        self.assertEqual(len(self.calls), HF.HF_DIFF_MAX + 2)   # cached three reused, the rest fetched

    def test_old_run_windows_past_newest_120_rows(self):
        t0, end = NOW - 90000, NOW - 89000
        self._write("aaaaaaaa1111", {"old": _run(self.repo, t0, end, end)})
        rows = [_row(NOW - 10 * i, "fast", 0, "eeee555") for i in range(300)] + \
               [_row(end - 10, "full", 0, "cccc333"), _row(t0 + 10, "full", 1, "bbbb222"), _row(t0 - 100, "full", 0, "aaaa111")]
        n = self._nodes(HF.flow(self.repo, rows, {})[0])
        self.assertEqual((n["gate"]["st"], n["gate"]["v"]["rows"], n["gate"]["v"]["r2g"]), ("ok", 2, True))
        self.assertEqual((n["edit"]["st"], n["edit"]["v"]["from"], n["edit"]["v"]["to"]), ("ok", "aaaa111", "cccc333"))

    def test_run_heads_and_commits_without_evidence(self):
        t0, end = NOW - 1000, NOW - 200
        r = _run(self.repo, t0, end, end)
        r["h0"], r["h1"] = "aaaa111", "dddd444"
        self._write("aaaaaaaa1111", {"chg": r})
        cms = [{"h": "ffff999", "ct": NOW - 10}, {"h": "cccc333", "ct": end + 30}, {"h": "bbbb222", "ct": t0 + 50}, {"h": "<x>", "ct": end}]
        n = self._nodes(HF.flow(self.repo, [], {}, commits=cms)[0])
        self.assertEqual((n["edit"]["st"], n["edit"]["v"]["from"], n["edit"]["v"]["to"]), ("ok", "aaaa111", "cccc333"))
        self.assertEqual((n["commit"]["st"], n["commit"]["v"], n["commit"]["why"]), ("ok", {"head": "cccc333", "dirty": None}, ""))
        n = self._nodes(HF.flow(self.repo, [], {})[0])   # no commit in the window: runs.json h1
        self.assertEqual((n["edit"]["v"]["to"], n["commit"]["v"]["head"]), ("dddd444", "dddd444"))
        r["h1"] = "aaaa111"   # nothing committed
        self._write("aaaaaaaa1111", {"chg": r})
        self.assertEqual(self._nodes(HF.flow(self.repo, [], {})[0])["commit"]["st"], "none")

    def test_bad_run_heads_dropped(self):
        r = _run(self.repo, NOW - 1000, NOW - 200, NOW - 200)
        r["h0"], r["h1"] = "zzzz;rm", "AAAA1111"
        self._write("aaaaaaaa1111", {"chg": r})
        n = self._nodes(HF.flow(self.repo, [], {})[0])
        self.assertEqual((n["edit"]["st"], n["edit"]["v"]["from"], n["edit"]["v"]["to"]), ("none", "", ""))
        self.assertEqual(n["edit"]["why"], "norec")
        self.assertEqual(self.calls, [])

    def test_why_values(self):
        t0 = NOW - 1000
        st = {"구현": {"s": "done", "t0": t0, "t1": t0, "n": 1}, "Review": {"s": "skip", "t0": t0, "t1": t0, "n": 0}}
        self._write("aaaaaaaa1111", {"open": _run(self.repo, t0, NOW - 10, 0.0, st)})
        why = lambda fl: dict((x["k"], x["why"]) for x in fl["nodes"])
        w = why(HF.flow(self.repo, [], {})[0])   # nothing recorded, whole file read
        self.assertEqual((w["gate"], w["edit"], w["commit"], w["keep"], w["review"], w["req"]), ("norec", "norec", "norec", "norec", "", ""))
        fl = HF.flow(self.repo, [], {}, floor=t0 + 100)[0]
        self.assertEqual((fl["floor"], why(fl)["gate"], why(fl)["edit"]), (t0 + 100, "window", "window"))
        w = why(HF.flow(self.repo, [_row(t0 - 3000, "full", 0, "aaaa111")], {}, floor=t0 - 4000)[0])
        self.assertEqual((w["gate"], w["commit"], w["edit"]), ("pending", "pending", ""))   # run still open
        w = why(HF.flow(self.repo, [_row(t0 + 10, "full", 0, "bbbb222", dirty=True)], {})[0])
        self.assertEqual((w["commit"], w["keep"], w["gate"]), ("pending", "pending", ""))   # dirty commit, keep before a clean one
        self._write("aaaaaaaa1111", {"noreview": _run(self.repo, t0, NOW - 10, NOW - 10)})
        row = _row(t0 + 10, "full", 0, "bbbb222")
        n = self._nodes(HF.flow(self.repo, [row], {"held": [{"mode": "full", "head": "bbbb222", "state": "unchecked"}]})[0])
        self.assertEqual((n["review"]["why"], n["keep"]["why"], n["commit"]["why"]), ("na", "pending", ""))
        shutil.rmtree(self.plm)
        os.makedirs(self.plm)
        w = why(HF.flow(self.repo, [row], {})[0])   # evidence-only flow
        self.assertEqual((w["guard"], w["review"], w["req"]), ("na", "na", "na"))

    def test_R2_gap_rows_not_attributed(self):
        # a run idle 8 h and then continued: the same session's gate rows and commits made while it rested are not its own
        t0, a, b, end = NOW - 40000, NOW - 39000, NOW - 10000, NOW - 9000
        r = _run(self.repo, t0, end, end)
        r["gp"] = [[a, b], [7, 3], "junk"]
        self._write("aaaaaaaa1111", {"chg": r})
        rows = [_row(end - 100, "full", 0, "cccc333"), _row((a + b) / 2, "full", 1, "eeee555"),
                _row(a + 30, "fast", 0, "bbbb222"), _row(t0 - 100, "full", 0, "aaaa111")]
        n = self._nodes(HF.flow(self.repo, rows, {})[0])
        self.assertEqual([x["ts"] for x in n["gate"]["rec"]], [end - 100, a + 30])   # gap row gone, before and after kept
        self.assertEqual(n["gate"]["st"], "ok")
        self.assertEqual(HF.runs(self.repo)[0]["gp"], [[a, b]])
        cms = [{"h": "dddd444", "ct": (a + b) / 2}, {"h": "cccc333", "ct": a + 10}]
        n = self._nodes(HF.flow(self.repo, [], {}, commits=cms)[0])
        self.assertEqual(n["commit"]["v"]["head"], "cccc333")   # the newer commit inside the gap is not the run's
        cms = [{"h": "dddd444", "ct": (a + b) / 2}, {"h": "ffff666", "ct": b + 100}]
        self.assertEqual(self._nodes(HF.flow(self.repo, [], {}, commits=cms)[0])["commit"]["v"]["head"], "ffff666")
        r["gp"] = []   # control: without the gap the rest-time commit wins
        self._write("aaaaaaaa1111", {"chg": r})
        cms = [{"h": "dddd444", "ct": (a + b) / 2}, {"h": "cccc333", "ct": a + 10}]
        self.assertEqual(self._nodes(HF.flow(self.repo, [], {}, commits=cms)[0])["commit"]["v"]["head"], "dddd444")

    def test_R2_edit_excludes_gap_commits(self):
        # the edit node diffs h0..(last commit before the rest) + (last commit of the rest)..b: rest commits are not counted
        t0, a, b, end = NOW - 40000, NOW - 39000, NOW - 10000, NOW - 9000
        r = _run(self.repo, t0, end, end)
        r["gp"], r["h0"], r["h1"] = [[a, b]], "0000fff", "9999eee"
        self._write("aaaaaaaa1111", {"chg": r})
        cms = [{"h": "3333ccc", "ct": b + 100}, {"h": "2222bbb", "ct": (a + b) / 2}, {"h": "1111aaa", "ct": t0 + 100}]
        n = self._nodes(HF.flow(self.repo, [], {}, commits=cms)[0])["edit"]
        self.assertEqual(self.calls, [(self.repo, "0000fff", "1111aaa"), (self.repo, "2222bbb", "3333ccc")])
        self.assertEqual((n["st"], n["v"]["commits"], n["v"]["files"], n["v"]["gap"]), ("ok", 4, 1, 1))
        self.assertEqual(n["rec"], [{"path": "src/a.py", "add": 6, "del": 2}])   # one path on both sides = one file
        # b not placeable in time (h1 outside the commit list): the count is unknown, never the uncut a..b
        self.calls[:] = []
        HF._HF_CACHE.clear()
        n = self._nodes(HF.flow(self.repo, [], {}, commits=cms[1:2])[0])["edit"]
        self.assertEqual((n["st"], n["v"]["commits"], n["v"]["gap"], self.calls), ("none", None, 1, []))
        # control: no commit inside the rest -> one plain diff
        n = self._nodes(HF.flow(self.repo, [], {}, commits=[cms[0], cms[2]])[0])["edit"]
        self.assertEqual((self.calls, n["v"]["commits"], "gap" in n["v"]), ([(self.repo, "0000fff", "3333ccc")], 2, False))


class GuardsTest(unittest.TestCase):
    """guards(): R4 «before edit» checkpoint — deny sums, unknown runs, whitelisted codes, project and 7 d window."""

    setUp, tearDown, _write, _fake_diff = FlowTest.setUp, FlowTest.tearDown, FlowTest._write, FlowTest._fake_diff

    def test_r4_sums_unknown_codes(self):
        a = _run(self.repo, NOW - 500, NOW - 10)
        a["deny"], a["dl"] = 3, [{"t": NOW - 300, "c": "jump", "title": "secret title"}, {"t": NOW - 200, "c": "evil<code>"},
                                 {"t": NOW - 100, "c": "agent"}]
        b = _run(self.repo, NOW - 600, NOW - 20)
        b["deny"], b["dl"] = 2, [{"t": NOW - 400, "c": "jump"}]
        z = _run(self.repo, NOW - 700, NOW - 30)
        z["deny"], z["dl"] = 0, []
        other = _run(os.path.join(self.tmp, "elsewhere"), NOW - 500, NOW - 10)
        other["deny"], other["dl"] = 9, [{"t": NOW - 300, "c": "gate"}]
        stale = _run(self.repo, NOW - HF.HF_KEEP_S - 900, NOW - HF.HF_KEEP_S - 1)
        stale["deny"] = 5
        self._write("aaaaaaaa1111", {"a": a, "b": b, "zero": z, "old": _run(self.repo, NOW - 800, NOW - 40)})
        self._write("bbbbbbbb2222", {"other": other, "stale": stale})
        g = HF.guards(os.path.join(self.repo, "sub"))
        self.assertEqual(g, {"runs": 4, "deny": 5, "unknown": 1, "codes": {"jump": 2, "agent": 1}})
        self.assertNotIn("secret", json.dumps(g))
        self.assertEqual(self.calls, [])   # no git

    def _ledger(self, rows):
        d = os.path.join(ST.OC_EVAL_DIR, OC.repo_key(self.repo))
        os.makedirs(d)
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))

    def test_ledger_runs_counted_once(self):
        """plmark keeps a few runs per pipeline; the ledger holds the rest of the 7 days."""
        end = lambda name, t0, deny, dc: {"name": name, "t0": t0, "end": t0 + 50, "deny": deny, "dc": dc}
        self._ledger([end("fix", NOW - 9000, 2, {"jump": 2}), end("fix", NOW - 5000, 1, {"verdict": 1, "evil": 4}),
                      end("fix", NOW - 500, 1, {"jump": 1}), end("fix", NOW - HF.HF_KEEP_S - 900, 7, {"gate": 7})])
        both = _run(self.repo, NOW - 500, NOW - 450, NOW - 450)   # ended, in the ledger too
        both["deny"], both["dl"] = 1, [{"t": NOW - 460, "c": "jump"}]
        opn = _run(self.repo, NOW - 300, NOW - 10)
        opn["deny"], opn["dl"] = 1, [{"t": NOW - 200, "c": "agent"}]
        self._write("aaaaaaaa1111", {"old-name": both, "chg": opn})   # renamed since: the ledger row carries the new name
        self._write("bbbbbbbb2222", {"chg": opn})                     # the same open run in a second session's file
        self.assertEqual(HF.guards(self.repo), {"runs": 4, "deny": 5, "unknown": 0, "codes": {"jump": 3, "verdict": 1, "agent": 1}})
        self.assertEqual(HF.guards("", runs=[])["runs"], 0)   # demo never reads the ledger

    def test_empty_and_demo_runs(self):
        self.assertEqual(HF.guards(self.repo), {"runs": 0, "deny": 0, "unknown": 0, "codes": {}})
        r = dict(_run("", NOW - 500, NOW - 10), sid="d3m0f10w0000", name="demo", deny=1, dl=[{"t": NOW - 300, "c": "stop"}])
        self.assertEqual(HF.guards("", runs=[r]), {"runs": 1, "deny": 1, "unknown": 0, "codes": {"stop": 1}})

    def test_resume_kept_garbage_dropped(self):
        a = _run(self.repo, NOW - 500, NOW - 10)
        a["dl"] = [{"t": NOW - 300, "c": "jump", "r": NOW - 250}, {"t": NOW - 200, "c": "gate", "r": "later"},
                   {"t": NOW - 100, "c": "tag", "r": NOW - 150}, {"t": NOW - 90, "c": "stop", "r": True}]
        self._write("aaaaaaaa1111", {"a": a})
        got = HF.runs(self.repo)
        self.assertEqual([e.get("rt") for e in got[0]["dl"]], [NOW - 250, None, None, None])
        self.assertEqual(HF.runs("", runs=[]), [])


if __name__ == "__main__":
    unittest.main()
