"""hooks/pl_flow.py findings (#281): a gate catch or judge «n» is counted on the run and the ledger row (R3), and the
session gets one context line per item per run naming stage + item only (R4). Tmp dirs only, fixed clock."""
import io
import json
import unittest
from unittest import mock

from tests import test_pl_flow as F   # ⚠not `from … import Flow`: its tests would run again here
from tests import test_pl_flow_judge as J
from tests import test_pl_flow_verdict as V
from tests._load import chouette  # noqa: F401  (package bootstrap)
from tests._plflow import own

H = F.H
N, SID = F.N, F.SID
_Base = type("_Base", (J.Judge,), {k: None for k in dir(J.Judge) if k.startswith("test")})   # helpers only
GATE = "Chouette finding: gate of stage 검증"


class Findings(_Base):
    def line(self, const, title="검증"):
        return getattr(own(H, const), const) % (title, N)

    def to_verify_fail(self, rc=1):
        """Run through 검증, record its gate as `rc` (None = no row) and send it back to 구현; returns that Pre's output."""
        for s in ("설계", "구현", "검증"):
            self.t += 1
            self.ev("PreToolUse", s), self.ev("PostToolUse", s)
        if rc is not None:
            self.gate_ran(rc)
        self.t += 1
        return self.ev("PreToolUse", "구현", tool="SendMessage", to="impl1")

    def again(self, rc=None):
        """Second round after to_verify_fail: 구현 reports, 검증 runs again with gate `rc`, back to 구현."""
        self.ev("PostToolUse", "구현", tool="SendMessage")
        self.t += 1
        self.ev("PreToolUse", "검증"), self.ev("PostToolUse", "검증")
        if rc is not None:
            self.gate_ran(rc)
        self.t += 1
        return self.ev("PreToolUse", "구현", tool="SendMessage", to="impl1")

    def test_r4_gated_loop_back_one_line_per_run(self):
        """R4: the first gated loop-back gets one Pre line; the second in the same run gets none."""
        o = self.to_verify_fail()
        self.assertEqual(o["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", o)
        self.assertEqual(o["additionalContext"].count("Chouette finding"), 1)
        self.assertIn(GATE + " (pipeline %s)" % N, o["additionalContext"])
        self.assertNotIn("task", o["additionalContext"])   # tool input never reaches the line
        self.assertIsNone(self.again(1))
        r = self.run_()
        self.assertEqual((r["gc"], r["fn"]), ({"검증": 2}, ["g|검증"]))

    def test_sent_back_after_a_recorded_pass_is_not_a_catch(self):
        """The gate row of this pass decides: rc 0 = sent back for another reason, rc 1 = a catch, no row = unknown."""
        for rc, gc in ((0, {}), (1, {"검증": 1}), (None, {})):
            with self.subTest(rc=rc):
                o = self.to_verify_fail(rc)
                t = (o or {}).get("additionalContext", "")
                self.assertNotIn("permissionDecision", o or {})
                self.assertEqual(self.run_().get("gc") or {}, gc)
                self.assertEqual("failed in this run" in t, rc == 1)
                self.assertEqual(t, {0: "", 1: self.line("FD_GATE"), None: self.line("FD_GATE_UNK")}[rc])
                self.assertEqual(self.close()[-1]["gc"], gc)
                self.t += 10

    def test_unknown_line_once_per_run(self):
        self.assertEqual(self.to_verify_fail(None)["additionalContext"], self.line("FD_GATE_UNK"))
        self.assertIsNone(self.again())
        r = self.run_()
        self.assertEqual((r.get("gc") or {}, r["fn"], r["loops"]), ({}, ["u|검증"], {"검증": 2}))

    def test_declared_fail_uses_the_recorded_rc(self):
        for i, (rc, gc, name) in enumerate(((1, {"검증": 1}, "FD_GATE"), (0, {}, ""), (None, {}, "FD_GATE_UNK"))):
            with self.subTest(rc=rc):
                self.t = 2000.0 + 100 * i
                self.stage("설계", "codex"), self.stage("구현", "codex")
                t = self.stage("검증", "codex", fail=True, rc=rc).split("\n")
                self.assertTrue(t[0].startswith("FAIL (round 1/2)"))   # the hand-off does not depend on the evidence
                self.assertEqual(t[1:], [self.line(name)] if name else [])
                self.assertEqual(self.run_().get("gc") or {}, gc)
                self.close()

    def test_red_row_of_an_earlier_pass_is_unknown(self):
        """Real _gate_results: the second pass ran no gate, so the first pass's red row is not counted again."""
        self.assertIn(GATE, self.to_verify_fail(1)["additionalContext"])
        self.assertEqual(self.again()["additionalContext"], self.line("FD_GATE_UNK"))
        self.assertEqual((self.run_()["gc"], self.run_()["fn"]), ({"검증": 1}, ["g|검증", "u|검증"]))

    def test_r3_ledger_row_has_gc_and_sid(self):
        self.to_verify_fail()
        rows = self.close()
        self.assertEqual((rows[0]["gc"], rows[0]["sid"]), ({"검증": 1}, SID))

    def test_r3_clean_run_writes_empty_gc(self):
        """No gate failed = {} on the row; a row without gc stays an older, unknown row."""
        self.ev("PreToolUse", "설계"), self.ev("PostToolUse", "설계")
        self.assertEqual(self.close()[0]["gc"], {})

    def test_r3_ungated_review_loop_back_no_gc(self):
        self.to_verify_fail()
        self.ev("PostToolUse", "구현", tool="SendMessage")
        for s in ("검증", "리뷰"):
            self.t += 1
            self.ev("PreToolUse", s), self.ev("PostToolUse", s)
        self.t += 1
        self.assertIsNone(self.ev("PreToolUse", "구현", tool="SendMessage", to="impl1"))   # 리뷰 has no gate
        self.assertEqual(self.run_()["gc"], {"검증": 1})

    def test_r4_return_value_stays_deny_only(self):
        """A Pre carrying only a finding line returns False: callers read the return as «denied»."""
        for s in ("설계", "구현", "검증"):
            self.t += 1
            self.ev("PreToolUse", s), self.ev("PostToolUse", s)
        self.gate_ran()
        self.t += 1
        ev = {"hook_event_name": "PreToolUse", "tool_name": "SendMessage", "session_id": SID, "cwd": self.proj,
              "tool_input": {"summary": "[pl:%s/구현] fix" % N, "to": "impl1"}, "transcript_path": self.tp}
        out = io.StringIO()
        del own(H, "_FD_NOTE")._FD_NOTE[:]
        with mock.patch("sys.stdout", out):
            got = H._flow("cc", ev)
        self.assertIs(got, False)
        self.assertIn(GATE, out.getvalue())

    def test_r4_pre_line_merges_with_none_nudge(self):
        o = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": GATE}})
        with mock.patch.object(own(H, "_NONE_NOTE"), "_NONE_NOTE", ["nudge", self.proj, self.t]), mock.patch.object(own(H, "_none_stamp"), "_none_stamp", lambda *a: None):
            h = json.loads(own(H, "_none_emit")._none_emit(o))["hookSpecificOutput"]
        self.assertEqual(h["additionalContext"], GATE + "\n\nnudge")

    def test_r4_judge_n_one_line_pass_b_silent(self):
        self.design()
        self.agent("ja", J._report("JUDGE: scope=y slices=n tests=y risks=n"))
        self.agent("jb", J._report("JUDGE: risks=n tests=y slices=n scope=y"))
        self.assertIsNone(self.jev("PreToolUse", "설계", "a"))
        o = self.jev("PostToolUse", "설계", "a", resp={"agentId": "ja"})
        self.assertEqual(o["hookEventName"], "PostToolUse")
        self.assertEqual(o["additionalContext"], own(H, "FD_JUDGE").FD_JUDGE % ("slices,risks", "설계", N))
        self.assertNotIn(J.BODY, o["additionalContext"])
        self.assertIsNone(self.jev("PreToolUse", "설계", "b"))
        self.assertIsNone(self.jev("PostToolUse", "설계", "b", resp={"agentId": "jb"}))   # same items: silent
        self.assertEqual(self.run_()["fn"], ["j|설계|slices", "j|설계|risks"])

    def test_r4_judge_all_y_or_running_silent(self):
        self.design()
        self.agent("ja", J._report("JUDGE: scope=y slices=y tests=y risks=y"))
        self.agent("jb", V._running())
        self.jev("PreToolUse", "설계", "a")
        self.assertIsNone(self.jev("PostToolUse", "설계", "a", resp={"agentId": "ja"}))
        self.jev("PreToolUse", "설계", "b")
        self.assertIsNone(self.jev("PostToolUse", "설계", "b", resp={"agentId": "jb"}))   # unknown is not «n»

    def stage(self, title, plat, fail=False, rc=None):
        self.assertEqual(self.sh(": [pl:%s/%s]" % (N, title), "PreToolUse", plat=plat, tool="Bash"), "")
        if rc is not None:
            self.gate_ran(rc)
        v = self.sh("echo '[pl-end:%s/%s%s]'" % (N, title, "|fail" if fail else ""), "PostToolUse", plat=plat, tool="Bash")
        return json.loads(v)["hookSpecificOutput"]["additionalContext"] if v else ""

    def test_r4_codex_end_fail_gated(self):
        self.stage("설계", "codex"), self.stage("구현", "codex")
        t = self.stage("검증", "codex", fail=True, rc=1)
        self.assertTrue(t.startswith("FAIL (round 1/2)"))
        self.assertEqual(t.split("\n")[-1], own(H, "FD_GATE").FD_GATE % ("검증", N))
        self.assertEqual(self.run_()["gc"], {"검증": 1})

    def test_r4_codex_pre_loop_back_no_context(self):
        """Pre context is cc-only: a codex start marker going back from gated 검증 prints nothing, gc still counts."""
        self.stage("설계", "codex"), self.stage("구현", "codex")
        self.assertEqual(self.sh(": [pl:%s/검증]" % N, "PreToolUse", plat="codex", tool="Bash"), "")
        self.gate_ran()
        self.assertEqual(self.sh(": [pl:%s/구현]" % N, "PreToolUse", plat="codex", tool="Bash"), "")
        self.assertEqual((self.run_()["gc"], self.run_()["fn"]), ({"검증": 1}, ["g|검증"]))

    def test_r4_pi_records_gc_without_text(self):
        """pi is not in EMIT: the catch is counted, nothing is printed."""
        self.stage("설계", "pi"), self.stage("구현", "pi")
        self.assertEqual(self.stage("검증", "pi", fail=True, rc=1), "")
        self.assertEqual(self.run_()["gc"], {"검증": 1})


if __name__ == "__main__":
    unittest.main()
