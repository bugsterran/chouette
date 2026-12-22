"""Harness «Gate cost» (chouette/harness_cost.py): tmp plmark dir, no evidence file, fixed clock — no live files."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette

load()
HC = chouette("harness_cost")
HF = chouette("harness_flow")
OH = chouette("otel_hooks")
OC = chouette("pl_outcome")
NOW = 1_800_000_000.0
SID = "aaaaaaaa1111"
_real_policy = HC._policy   # captured before setUp stubs it


def _run(dl, st=None, name="change", sid=SID, t0=NOW - 7200):
    return {"sid": sid, "name": name, "t0": t0, "t1": NOW - 60, "end": NOW - 60, "deny": len(dl), "dl": dl,
            "st": st or {"build": {"s": "done", "t0": t0, "t1": NOW - 60, "n": 1}}}


class CostTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hc-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.proj = os.path.realpath(os.path.join(self.tmp, "proj"))
        os.makedirs(os.path.join(self.proj, ".claude", "pipelines"))
        for obj, k, v in ((HF, "HF_DIR", os.path.join(self.tmp, "plmark")), (HF, "_now", lambda: NOW),
                          (OC, "OC_EVAL_DIR", os.path.join(self.tmp, "eval")),
                          (HC.harness_evidence, "EV_FILE", os.path.join(self.tmp, "evidence.jsonl")),
                          (HC.toolinv, "_raw_items", lambda: []),
                          (HC, "_now", lambda: NOW), (HC, "_policy", lambda proj: None)):
            p = mock.patch.object(obj, k, v)
            p.start()
            self.addCleanup(p.stop)

    def cost(self, runs, **kw):
        kw.setdefault("stops", [])
        kw.setdefault("hook", {"n": 0, "rows": []})
        return HC.cost(self.proj, runs=runs, **kw)

    def test_r1_stop_in_30m_overridden(self):
        t = NOW - 5000
        c = self.cost([_run([{"c": "jump", "t": t, "title": "review", "r": t + 60}])],
                      stops=[{"sid8": SID[:8], "pipeline": "change", "at": t + 600}, {"sid8": SID[:8], "pipeline": "other", "at": t + 10}])
        self.assertEqual((c["blocked"], c["overridden"], c["unknown"]), (1, 1, 0))
        self.assertEqual(c["ev"]["overridden"][0]["by"], "stop")

    def test_r1_skip_overridden(self):
        t = NOW - 5000
        st = {"review": {"s": "skip", "t0": t + 300, "t1": t + 300, "n": 0}}
        c = self.cost([_run([{"c": "gate", "t": t, "title": "review", "r": t + 60}], st=st)])
        self.assertEqual(c["overridden"], 1)
        self.assertEqual(c["ev"]["overridden"][0]["by"], "skip")

    def test_r1_policy_off_mtime_overridden(self):
        t = NOW - 5000
        fp = os.path.join(self.proj, ".claude", "pipelines", "_policy.json")
        with open(fp, "w", encoding="utf-8") as f:
            f.write('{"enforce": "off"}')
        os.utime(fp, (t + 900, t + 900))
        with mock.patch.object(HC, "_policy", _real_policy):
            c = self.cost([_run([{"c": "gate", "t": t, "title": "review", "r": t + 60}])])
        self.assertEqual(c["overridden"], 1)
        self.assertEqual(c["ev"]["overridden"][0]["by"], "strict_off")
        with open(fp, "w", encoding="utf-8") as f:
            f.write('{"enforce":"writes"}')
        self.assertIsNone(_real_policy(self.proj))   # strict on again: no signal
        os.remove(fp)
        self.assertIsNone(_real_policy(self.proj))   # deleted: no signal

    def test_r1_policy_extra_key_still_strict(self):
        fp = os.path.join(self.proj, ".claude", "pipelines", "_policy.json")
        with open(fp, "w", encoding="utf-8") as f:
            f.write('{"enforce": "writes", "note": "x"}')
        self.assertIsNone(_real_policy(self.proj))

    def test_r1_signal_after_30m_not_overridden(self):
        t = NOW - 9000
        st = {"review": {"s": "skip", "t0": t + 1801, "t1": t + 1801, "n": 0}}
        c = self.cost([_run([{"c": "gate", "t": t, "title": "review", "r": t + 60}], st=st)],
                      stops=[{"sid8": SID[:8], "pipeline": "change", "at": t - 1}], policy=t + 4000)
        self.assertEqual((c["blocked"], c["overridden"], c["unknown"]), (1, 0, 0))   # resumed and the window passed: complied
        self.assertEqual(c["ev"]["blocked"][0]["by"], "")

    def test_r2_no_resume_or_pending_is_unknown(self):
        dl = [{"c": "gate", "t": NOW - 9000, "title": "a"},                      # no resume recorded, none later for this stage
              {"c": "jump", "t": NOW - 600, "title": "b", "r": NOW - 500},     # within 30 min
              {"c": "tag", "t": NOW - 8000, "title": "c", "r": "soon"}]        # garbage resume = none
        c = self.cost([_run(dl)])
        self.assertEqual((c["blocked"], c["overridden"], c["unknown"]), (3, 0, 3))
        self.assertEqual(sorted(r["by"] for r in c["ev"]["unknown"]), ["none", "none", "pending"])

    def ev(self, ts, *secs, **kw):
        return dict({"kind": "check", "ts": ts, "mode": "fast", "steps": [{"name": "s%d" % i, "rc": 0, "secs": x} for i, x in enumerate(secs)]}, **kw)

    def test_gate_time_sums_step_seconds(self):
        """Measured check time only: a long stage that has a gate adds nothing."""
        st = {"check": {"s": "done", "t0": NOW - 50000, "t1": NOW - 1000, "n": 1}}
        rows = [self.ev(NOW - 100, 3, 0.0, 40.5), self.ev(NOW - 900, 100, mode="full"), self.ev(NOW - 950, 7, kind="ci"),
                self.ev(NOW - HF.HF_KEEP_S - 1, 500)]
        c = self.cost([_run([], st=st, t0=NOW - 50000)], evidence=rows)
        self.assertEqual((c["gate_ms"], c["gate_lb"]), (143500, False))
        self.assertEqual([(r["code"], r["stage"], r["ts"], r["dur_ms"], r["by"]) for r in c["ev"]["gate"]],
                         [("fast", "", NOW - 100, 43500, ""), ("full", "", NOW - 900, 100000, "")])

    def test_gate_time_unknown_seconds_is_a_lower_bound(self):
        for bad in (self.ev(NOW - 50, None), self.ev(NOW - 50, "9"), self.ev(NOW - 50), self.ev(NOW - 50, 0.0)):   # one step at 0 = no start time kept
            c = self.cost([], evidence=[bad, self.ev(NOW - 100, 5, 5)])
            self.assertEqual((c["gate_ms"], c["gate_lb"], c["ev"]["gate"][0]["dur_ms"]), (10000, True, None), bad)
            self.assertIsNone(self.cost([], evidence=[bad])["gate_ms"], bad)   # never 0
        c = self.cost([], evidence=[self.ev(NOW - 50, 5, None)])
        self.assertEqual((c["gate_ms"], c["gate_lb"]), (5000, True))

    def test_gate_time_cut_read_is_a_lower_bound(self):
        rows = [self.ev(NOW - 100, 5, 5)]
        for floor, lb in ((0.0, False), (NOW - HF.HF_KEEP_S - 5, False), (NOW - 200, True)):
            with mock.patch.object(HC.harness_evidence, "scan", lambda proj: (rows, floor)):
                self.assertEqual(self.cost([])["gate_lb"], lb, floor)

    def test_burst_of_denies_shares_the_resume(self):
        t = NOW - 9000
        dl = [{"c": "gate", "t": t, "title": "a"}, {"c": "gate", "t": t + 10, "title": "a"}, {"c": "gate", "t": t + 20, "title": "a", "r": t + 60}]
        c = self.cost([_run(dl)])
        self.assertEqual((c["blocked"], c["unknown"], c["pause_ms"]), (3, 0, 60000))   # one span, not three
        c = self.cost([_run([dict(dl[0], title="b")] + dl[1:])])
        self.assertEqual((c["unknown"], c["ev"]["unknown"][0]["stage"]), (1, "b"))     # another stage: stays unknown
        far = [dl[0], {"c": "jump", "t": t + 5, "title": "b", "r": t + 8}, dict(dl[2], t=t + 5000, r=t + 5060)]
        self.assertEqual(self.cost([_run(far)])["unknown"], 1)                         # resumed in between: not the same burst

    def test_hook_upper_bound(self):
        rows = {"n": 3, "rows": [{"ev": "PreToolUse", "ms": 40}]}
        seen = []
        items = [{"kind": "hook", "scope": s, "on": on, "key": ("hook", e, i), "entry": {"matcher": s + e}}
                 for i, (s, e, on) in enumerate((("user", "PostToolUse", True), ("project", "PostToolUse", True), ("plugin", "PostToolUse", False),
                                                 ("user", "Stop", True)))]
        over = lambda *a: seen.append(a) or True
        with mock.patch.object(OH, "_oh_view", lambda since, top=0: rows), mock.patch.object(HC.toolinv, "_raw_items", lambda: items), \
                mock.patch.object(OH, "hook_over", over):
            c = self.cost([], hook=None)
            self.assertEqual((c["hook_ms"], c["hook_ub"]), (40, True))
            self.assertEqual([(a[0], a[1], a[3]) for a in seen], [("PreToolUse", "", ["userPostToolUse"])])
            with mock.patch.object(HC.toolinv, "_raw_items", side_effect=OSError):
                self.assertIs(self.cost([], hook=None)["hook_ub"], False)   # cannot be told
            rows["n"] = 0
            c = self.cost([], hook=None)
            self.assertEqual((c["hook_ms"], c["hook_ub"]), (None, False))
        self.assertIs(self.cost([], hook={"n": 1, "rows": []})["hook_ub"], False)

    def test_r3_pause_union_intervals(self):
        dl = [{"c": "gate", "t": NOW - 9000, "title": "a", "r": NOW - 8000},
              {"c": "jump", "t": NOW - 8500, "title": "a", "r": NOW - 7500},
              {"c": "tag", "t": NOW - 6000, "title": "a", "r": NOW - 5900},
              {"c": "tag", "t": NOW - 5000, "title": "a"}]   # no resume and no later block: left out of the time
        c = self.cost([_run(dl)])
        self.assertEqual(c["pause_ms"], (1500 + 100) * 1000)
        self.assertEqual(len(c["ev"]["pause"]), 3)

    def test_r3_missing_data_is_none_not_zero(self):
        c = self.cost([])   # no runs, no evidence, no hook data
        for k in ("blocked", "overridden", "unknown", "gate_ms", "hook_ms", "pause_ms"):
            self.assertIsNone(c[k], k)
        c = self.cost([_run([], st={"check": {"s": "done", "t0": NOW - 50, "t1": NOW - 10, "n": 1}})])
        self.assertIsNone(c["gate_ms"])   # a run without a recorded check: not measured
        self.assertEqual(c["blocked"], 0)

    def test_r3_hook_overhead_from_oh(self):
        fp = os.path.join(self.tmp, "otel-hooks.json")
        day = OH._ymd(NOW - 3600)
        with open(fp, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "d": {day: {"PreToolUse": [10, 4000, 0], "Stop": [2, 500, 0]}, "1999-01-01": {"Stop": [5, 9999, 0]}}}, f)
        saved = (dict(OH._oh), dict(OH._ohn), dict(OH._ohx), dict(OH._oh_meta))
        for d in (OH._oh, OH._ohn, OH._ohx):
            d.clear()
        OH._oh_meta.update(loaded=False, dirty=False)

        def restore():
            for d, v in zip((OH._oh, OH._ohn, OH._ohx, OH._oh_meta), saved):
                d.clear()
                d.update(v)
        self.addCleanup(restore)
        with mock.patch.object(OH, "OH_FILE", fp):
            c = HC.cost(self.proj, runs=[], stops=[])
        self.assertEqual(c["hook_ms"], 4500)
        self.assertEqual(sorted(r["code"] for r in c["ev"]["hook"]), ["PreToolUse", "Stop"])

    def test_blocked_equals_guards_tile(self):
        """«Blocked» and the «Before edit» tile share one screen: same runs (ledger + plmark), same 7 days."""
        t, led = NOW - 5000, os.path.join(OC.OC_EVAL_DIR, OC.repo_key(self.proj))
        both = _run([{"c": "jump", "t": t, "title": "review", "r": t + 60}])      # complied, in the ledger too
        opn = dict(_run([{"c": "gate", "t": NOW - 300, "title": "check"}], name="fix", t0=NOW - 900), end=0)
        os.makedirs(HF.HF_DIR)
        fp = os.path.join(HF.HF_DIR, SID + ".runs.json")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump({"runs": {r["name"]: dict(r, proj=self.proj) for r in (both, opn)}}, f)
        os.utime(fp, (NOW - 60, NOW - 60))
        os.makedirs(led)
        row = lambda t0, end, n, dc: json.dumps({"name": "change", "t0": t0, "end": end, "deny": n, "dc": dc}) + "\n"
        with open(os.path.join(led, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write(row(NOW - 90000, NOW - 80000, 3, {"jump": 2, "verdict": 1}) + row(NOW - 7200, NOW - 60, 1, {"jump": 1})
                    + row(NOW - HF.HF_KEEP_S - 900, NOW - HF.HF_KEEP_S - 1, 9, {"jump": 9}))
        c, g = HC.cost(self.proj, stops=[], hook={"n": 0, "rows": []}), HF.guards(self.proj)
        self.assertEqual((c["blocked"], c["period_s"]), (g["deny"], HF.HF_KEEP_S))
        self.assertEqual((c["blocked"], c["overridden"], c["unknown"]), (5, 0, 4))   # ledger-only blocks have no time: unknown, never complied
        self.assertEqual(sorted((r["code"], r["ts"]) for r in c["ev"]["unknown"] if r["ts"] is None), [("jump", None), ("jump", None), ("verdict", None)])
        self.assertEqual((len(c["ev"]["blocked"]), len(c["ev"]["unknown"])), (5, 4))

    def test_no_deny_count_is_not_zero(self):
        r = _run([])
        del r["deny"]
        self.assertIsNone(self.cost([r])["blocked"])

    def test_r4_evidence_rows_whitelisted(self):
        t = NOW - 5000
        r = _run([{"c": "gate", "t": t, "title": "review", "r": t + 60, "input": "SECRET", "cmd": "rm -rf"}])
        r["cwd"] = "/secret"
        c = self.cost([r, _run([{"c": "evil", "t": t, "title": "x"}], sid="bbbbbbbb2222")],
                      stops=[{"sid8": SID[:8], "pipeline": "change", "at": t + 5, "body": "SECRET"}])
        self.assertEqual((c["blocked"], c["unknown"]), (2, 1))   # counted as on the guards tile …
        self.assertEqual([r["code"] for r in c["ev"]["blocked"]], ["gate"])   # … but an unknown code is never shown
        for rows in c["ev"].values():
            for row in rows:
                self.assertEqual(sorted(row), ["by", "code", "dur_ms", "stage", "ts"])
        self.assertNotIn("SECRET", json.dumps(c))
        self.assertNotIn("/secret", json.dumps(c))


if __name__ == "__main__":
    unittest.main()
