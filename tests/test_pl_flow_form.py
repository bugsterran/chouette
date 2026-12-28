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

    def test_a_heading_without_a_colon(self):
        bad = "\n- a.py:3 bad"
        for h in ("BLOCKING", "## BLOCKING", "**BLOCKING**", "### Blocking (2)", "BLOCKING - 2", "## Non-blocking", "### Blocking:", "**Blocking:**",
                  "**Non-blocking**: ", "### Blocking (2):"):
            self.assertEqual(P._form_bad(h + bad), 1, h)
            self.assertEqual(P._form_bad(h + "\n" + GOOD), 0, h)
            self.assertEqual(P._form_bad(h + "\n- none"), 0, h)
        for txt in ("BLOCKING issues were not found" + bad, "VERDICT: BLOCKING" + bad, "## BLOCKING\nNone." + bad, "Blocking: none of these stop a release" + bad,
                    "Blocking (as said): see below" + bad, "Blocking calls" + bad):   # prose, or a plain line that ends the section
            self.assertEqual(P._form_bad(txt), 0, txt)

    def test_a_heading_that_says_zero_is_an_empty_section(self):
        for h in ("### Blocking (0)", "BLOCKING 0", "BLOCKING - 0", "## Blocking (none)", "**BLOCKING (0)**", "### Non-blocking (0):", "BLOCKING (0):"):
            self.assertEqual(P._form_bad(h + "\n- checked all routes"), 0, h)
            self.assertEqual(P._form_bad(h + "\n- a.py:3 is wrong"), 1, h)
            self.assertEqual(P._form_bad(h + "\n- checked all routes\n## NONBLOCKING\n" + NIT), 1, h)
        for h in ("### Blocking (10)", "BLOCKING - 1", "## Blocking (none of them fixed)", "BLOCKING (all seen)"):
            self.assertEqual(P._form_bad(h + "\n- it never stops"), 1, h)

    def test_a_verdict_on_two_lines_is_not_a_heading(self):
        for v in ("**VERDICT**", "## Verdict", "VERDICT:", "**Verdict:**\n"):
            for w in ("**BLOCKING**", "BLOCKING", "Blocking (2)"):
                self.assertEqual(P._form_bad("%s\n%s\n- checked all routes" % (v, w)), 0, (v, w))
            self.assertEqual(P._form_bad(v + "\nBLOCKING\n- all read\n\n## BLOCKING\n" + NIT), 1, v)   # the section after it
            self.assertEqual(P._form_bad(v + "\nBLOCKING:\n" + NIT), 1, v)
        self.assertEqual(P._form_bad("VERDICT: CLEAN\nBLOCKING\n" + NIT), 1)

    def test_an_empty_section_in_other_words(self):
        """Closed list, whole line: a clean report goes on, a finding that starts with «None» does not."""
        for ln in ("- No findings.", "- nothing", "- N/A", "- **none**", "- `none`", "- (none)", "- 0", "- no blocking issues",
                   "- \ud574\ub2f9 \uc5c6\uc74c", "- \uc5c6\uc2b5\ub2c8\ub2e4", "- \uc5c6\uc74c", "- none\n- Checked all routes", "- none\n  all routes read"):
            self.assertEqual(P._form_bad("BLOCKING:\n%s\nNONBLOCKING:\n%s" % (ln, ln)), 0, ln)
        self.assertEqual(P._form_bad("BLOCKING: 0\nNONBLOCKING: 0"), 0)
        for ln in ("- None-check missing in a.py", "- nothing stops the loop", "- 0 is shown for unknown", "- none\n- a.py:3 is wrong", "- "):
            self.assertEqual(P._form_bad("BLOCKING:\n" + ln), 1, ln)

    def test_a_fence_after_a_finding_is_its_quote(self):
        f = "- a.py:3 | in -> out |"
        for want, txt in (
                (0, f + "\n```\nx = 1\n```"), (0, f + "\n\n```diff\n- x = 1\n+ x = 2\n\n- y\n```\n" + GOOD), (0, f + "\n~~~\n- a `b`\n~~~"),
                (0, f + "\n````\n```\n- x\n```\n````"), (0, f + "\n```diff\n- x = 1"), (1, f + "\n```\n```"),
                (1, f + "\n```\nx\n```\n" + NIT), (1, NIT + "\n```diff\n- x = 1\n```")):
            self.assertEqual(P._form_bad("BLOCKING:\n" + txt), want, txt)

    def test_a_report_inside_one_fence_is_still_read(self):
        """⚠Its closing mark is not a quote for the last finding."""
        for want, last in ((0, "- none"), (0, GOOD), (1, NIT), (1, "- a.py:3 | in -> out"), (0, "- a.py:3 | in -> out\n```diff\n- x\n```")):
            self.assertEqual(P._form_bad("```\n" + report(last) + "\n```\nAll routes read."), want, last)

    def test_a_number_on_the_heading_is_a_count(self):
        for want, txt in (
                (0, "BLOCKING: 1\n" + GOOD + "\nNON-BLOCKING: 2\n" + GOOD + "\n" + GOOD), (0, "**BLOCKING:** 1\n\n" + GOOD), (1, "BLOCKING: 1\n" + NIT),
                (1, "BLOCKING: 1"), (2, "BLOCKING: 1\nNON-BLOCKING: 1\n"), (1, "BLOCKING: 1\n- none"), (1, "BLOCKING: 2\nsee above\nNONBLOCKING: 0"),
                (1, "BLOCKING: 1\n- none\n- Checked all routes"), (1, "BLOCKING: 1\n- none\n- all read\n" + NIT), (1, "BLOCKING: 1 crash in a.py:3")):
            self.assertEqual(P._form_bad(txt), want, txt)

    def test_a_label_line_before_a_fence_keeps_the_section(self):
        f, q = "BLOCKING:\n- a.py:3 | in -> out\n", "\n```diff\n- x = 1\n```\n"
        for lab in ("Excerpt:", "\nDiff:", "**Code:**", "**Excerpt**:", "code: "):
            self.assertEqual(P._form_bad(f + lab + q), 0, lab)
            self.assertEqual(P._form_bad(f + lab + q + NIT), 1, lab)       # the next finding is still read
            self.assertEqual(P._form_bad(f + lab + "\nx = 1"), 1, lab)     # no fence: no quote
        self.assertEqual(P._form_bad(f + "Checked with this script:" + q), 1)

    def test_none_in_scope_is_a_note(self):
        for want, ln in ((0, "None in scope. Checked and holding: esc(), paths -> all fine"), (0, "**None in scope**: all routes read"), (0, "None in scope"),
                         (0, "None in scope.\n- Checked all routes"), (1, "None in scope. But a.py:3 is wrong"), (1, "None in scope.\n- a.py:3 is wrong"),
                         (1, "None in scope leaks out of the loop"), (1, "None-check missing in a.py")):
            self.assertEqual(P._form_bad("BLOCKING:\n- " + ln), want, ln)
            self.assertEqual(P._form_bad("BLOCKING: " + ln), want, ln)

    def test_the_reason_is_read_outside_quoted_code(self):
        self.assertEqual(P._form_bad(report("- a.py:3 | ugly | `def f() -> int`")), 1)
        self.assertEqual(P._form_bad(report("- a.py:3 | ugly\n```\ndef f() -> int:\n```")), 1)
        for ln in ("- a.py:3 | breaks `AGENTS.md` | `x`", "- a.py:3 | `[]` -> crash | `def f() -> int`"):
            self.assertEqual(P._form_bad(report(ln)), 0, ln)

    def test_the_message_names_the_empty_form(self):
        self.assertIn("«- none»", P.FORM_DENY)

    def test_a_long_token_is_quick(self):
        """⚠The hook has 5 s and holds the runs lock: a pattern that backtracks on one long token would run it out."""
        t = time.process_time()
        P._form_bad(report("- " + "a" * 60000 + " | in -> out | `x`", "- " + "-" * 60000, "- " + "`" * 60000))
        P._form_bad("```\n" + report("- none " + "*" * 60000 + "x", GOOD) + "\n" + "```x\n" * 40000 + "```\n" * 40001)
        for x in ("BLOCKING" + "*" * 60000 + "x", "Blocking" + " " * 60000 + "x", "Blocking:" + " *" * 30000 + "x", "BLOCKING (" + "*" * 60000,
                  "Blocking 2" + " " * 60000 + "x", "#" * 60000 + "x", "BLOCKING (0)" + " *" * 30000 + "x",
                  "*" * 60000 + "x\nBLOCKING", "VERDICT" + "* " * 30000 + "x\nBLOCKING"):
            P._form_bad(x)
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

    def test_an_error_in_the_check_never_blocks(self):
        with mock.patch.object(P, "_items", side_effect=RuntimeError):
            self.assertFalse(self.denied(self.leave(V._handback("VERDICT: BLOCKING\nBLOCKING:\n" + NIT))))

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
