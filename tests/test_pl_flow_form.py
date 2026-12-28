"""hooks/pl_flow.py findings form: a stage with `form: "findings"` is not left while a finding of its reports lacks file:line, the rule
or «input -> wrong result», or a quoted excerpt. An unreadable report never blocks; only a count leaves the report. Tmp dirs only."""
import copy
import io
import json
import os
import time
import unittest
from unittest import mock

from tests import test_pl_flow as F
from tests import test_pl_flow_verdict as V
from tests._load import ROOT, chouette, load

load()
PS = chouette("pipeline_schema")
P = V.H.plf_form
GOOD = "- web/js/a.js:12 | empty list -> shows «undefined» | `x = l[0].n` | check the length"
NIT = "- web/js/a.js:12 | the name could be shorter"
PIPE = copy.deepcopy(F.PIPE)
[s for s in PIPE["stages"] if s["title"] == "\ub9ac\ubdf0"][0]["form"] = "findings"
_Base = type("_Base", (V.Verdict,), {k: None for k in dir(V.Verdict) if k.startswith("test")})


def report(*nonblocking, blocking=("- none",)):
    return "\n".join(("VERDICT: CLEAN", "BLOCKING:") + tuple(blocking) + ("NONBLOCKING:",) + nonblocking)


class Form(unittest.TestCase):
    def test_counts(self):
        for want, txt in (
                (0, report("- none")), (0, report(GOOD)), (1, report(NIT)), (2, report(NIT, GOOD, NIT)),
                (1, report("- none", blocking=("- hooks/a.py:3 | breaks AGENTS.md rule 1",))),
                (1, report("- a file | in -> out | `x`")), (1, report("- a.py:3 | because | `x`")),
                (0, report("- a.py:3 | AGENTS.md rule 7 | `x`")), (0, report(GOOD) + "\n\nChecked:\n- all routes"), (0, report(GOOD) + "\nRules checked\n- a.py:3 is fine"),
                (0, "BLOCKING: none\nNONBLOCKING: none"), (1, "BLOCKING: a.py:3 is wrong"), (0, "no sections\n- a line"), (0, "")):
            self.assertEqual(P._form_bad(txt), want, txt)

    def test_complete_findings_in_other_shapes(self):
        """A true finding must never be stuck: files without an extension, any way to name a rule, wrapped lines, nested bullets."""
        for ln in ("- .githooks/pre-commit:12 | in -> out | `x`", "- LICENSE:3 | in -> out | `x`", "- C:\\\\a\\\\b.py:4 | in -> out | `x`",
                   "- a.py:12-20 | breaks Rule 1 (metadata only) | `x`", "- a.py:3, b.py:4 | breaks rules 1 and 7 | `a | b`",
                   "- a.py:3 | in -> out |\n  `x` | fix", "- a.py:3 | in -> out | `x`\n  - seen twice\n  - and here",
                   "1. a.py:3 | in -> out | `x`", "- None.", "- a.py:3 \u2014 in -> out \u2014 `x`", "- `a.py:3` | in -> out | `x`",
                   "- a.py:3 | in -> out |\n`x` | fix", "- bug | a.py:3 | in -> out | `x`"):
            self.assertEqual(P._form_bad(report(ln)), 0, ln)

    def test_incomplete_findings_in_other_shapes(self):
        for txt in ("BLOCKING:\n1. a.py:3 bad", "BLOCKING:\n  - a.py:3 bad", "BLOCKING (2):\n- a.py:3 bad", "**BLOCKING:**\n- a.py:3 bad",
                    "**BLOCKING**:\n- a.py:3 bad", "NONBLOCKING (all seen):\n- a.py:3 bad",
                    "BLOCKING:\n- it never stops | in -> out | `{max:1}`", "BLOCKING:\n- `a.py:3` | in -> out"):
            self.assertEqual(P._form_bad(txt), 1, txt)


    def test_a_long_token_is_quick(self):
        """⚠The hook has 5 s and holds the runs lock: a pattern that backtracks on one long token would run it out."""
        t = time.process_time()
        P._form_bad(report("- " + "a" * 60000 + " | in -> out | `x`", "- " + "-" * 60000, "- " + "`" * 60000))
        self.assertLess(time.process_time() - t, 1)


class Leave(_Base):
    def setUp(self):
        with mock.patch.object(F, "PIPE", PIPE):
            super().setUp()

    def declare(self, desc):
        ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": V.SID, "cwd": self.proj, "transcript_path": self.tp,
              "tool_input": {"command": "true", "description": desc}}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", io.StringIO()):
            V.H.main()

    def leave(self, rep):
        self.to_review()
        self.agent("a1", rep)
        self.review(["a1"])
        return self.goto()

    def test_denied_until_the_report_is_complete(self):
        bad = "VERDICT: BLOCKING\nBLOCKING:\n" + NIT
        o = self.leave(V._handback(bad))
        self.assertTrue(self.denied(o))
        self.assertIn("1 finding(s) lack", o["permissionDecisionReason"])
        self.assertEqual(self.run_()["dl"][-1]["c"], "form")           # not counted as a stage jump
        self.assertNotIn("shorter", o["permissionDecisionReason"])     # a count only, never the report text
        self.agent("a1", V._prompt() + V._handback("VERDICT: BLOCKING\nBLOCKING:\n" + GOOD), append=True)
        self.assertFalse(self.denied(self.goto()))

    def test_unknown_report_never_blocks(self):
        self.assertFalse(self.denied(self.leave(V._running())))

    def test_the_same_stage_may_go_on(self):
        self.to_review()
        self.agent("a1", V._handback(report(NIT)))
        self.review(["a1"])
        self.t += 1
        self.assertFalse(self.denied(self.ev("PreToolUse", "\ub9ac\ubdf0", tool="SendMessage", to="a1")))


    def test_a_missing_transcript_does_not_hide_another_report(self):
        self.to_review()
        self.agent("a2", V._handback(report(NIT)))
        self.review(["a1", "a2", "a3"])
        self.assertTrue(self.denied(self.goto()))

    def test_a_declared_skip_waives_this_pass_only(self):
        """The way out when the reviewer is gone; the stage is not marked skipped and the next pass is checked again."""
        self.assertTrue(self.denied(self.leave(V._handback("VERDICT: BLOCKING\nBLOCKING:\n" + NIT))))
        self.assertIn("[pl-skip:%s/\ub9ac\ubdf0]" % V.N, self.goto()["permissionDecisionReason"])
        self.declare("[pl-skip:%s/\ub9ac\ubdf0] reviewer gone" % V.N)
        self.assertNotEqual(self.run_()["st"]["\ub9ac\ubdf0"]["s"], "skip")
        self._round2()
        self.agent("a2", V._handback("VERDICT: BLOCKING\nBLOCKING:\n" + NIT))
        self.review(["a2"])
        self.assertTrue(self.denied(self.goto()))

    def test_main_marker_sees_the_same_deny(self):
        """pl_mark asks bash_denied: a refused Bash must not light the next stage."""
        self.to_review()
        self.agent("a1", V._handback(report(NIT)))
        self.review(["a1"])
        ev = {"session_id": V.SID, "cwd": self.proj, "tool_name": "Bash", "transcript_path": self.tp}
        self.assertTrue(V.H.bash_denied(ev, "[pl:%s/\uad6c\ud604] x" % V.N, V.H.plf_base.MARK_DIR))
        self.assertFalse(V.H.bash_denied(ev, "[pl:%s/\ub9ac\ubdf0] x" % V.N, V.H.plf_base.MARK_DIR))


class Schema(unittest.TestCase):
    def test_a_canvas_save_keeps_the_key(self):
        """Dropped from either key list, one save in the viewer turns the check off without a word."""
        with open(os.path.join(ROOT, "web/js/48c-pipeline-graph.js"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"const PLG_KEYS = \[[^\]]*'form'")
        self.assertIn("form", chouette("pipeline").STAGE_KEYS)

    def test_form_key(self):
        errs = lambda v: [e for e in PS.validate(dict(PIPE, stages=[dict(PIPE["stages"][0], form=v)] + PIPE["stages"][1:]), PIPE["name"]) if ".form" in e]
        self.assertEqual((errs("findings"), len(errs("x")), len(errs(1))), ([], 1, 1))


if __name__ == "__main__":
    unittest.main()
