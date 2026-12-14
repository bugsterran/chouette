"""«LLM judge» column of the Evaluation panel (web/js/48i plEvalJudge, R3/R4): score + agreement, «not scored» + reason, hidden without llm."""
import json
import os
import re
import shutil
import unittest

from tests._load import ROOT, js_fn
from tests.test_pl_eval_view import _node

FN = js_fn("plEvalJudge") + "\n"
ST = [{"title": "build", "catch": None, "red": "none"},
      {"title": "review", "catch": None, "red": "none", "llm": {"a": 2, "b": 3, "n": 4}}]
WHY = {"single": "only one pass", "missing": "no JUDGE line", "malformed": "JUDGE line malformed",
       "running": "pass still running", "rubric": "rubric unreadable", "none": "not judged yet"}


def panel(stages, lang="en", holdout=None):
    ev = {"ok": True, "stages": stages, "holdout": holdout}
    return _node(FN + "console.log(JSON.stringify(plEvalPanel(%s)));" % json.dumps(ev), lang)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class EvalJudgeJs(unittest.TestCase):
    def test_r3_score_and_agreement(self):
        p = panel(ST)
        self.assertIn("LLM judge</th>", p)
        self.assertIn("<span class=plejs>LLM score 2/4</span> <span class=pleja>agreement 3/4</span>", p)
        self.assertNotIn("No evaluation yet", p)                     # a judged stage is evaluation data
        rows = re.findall(r"<tr>.*?</tr>", p)
        self.assertIn("<td class=plej>–</td>", rows[1])            # unjudged stage: dash in the LLM column only
        self.assertNotIn("LLM", rows[2].split("<td class=plej>")[0])   # Catch / Red check / Agreement cells hold no LLM number

    def test_r4_not_scored_with_reason(self):
        for why, text in WHY.items():
            with self.subTest(why=why):
                p = panel([{"title": "review", "red": "none", "llm": {"why": why}}])
                self.assertIn("<span class=plejn>not scored</span> <span class=plejw>%s</span>" % text, p)
                self.assertNotIn("LLM score", p)
                self.assertNotIn("class=pleja", p)

    def test_r4_bad_numbers_are_not_scored(self):
        for v in ({"a": 5, "b": 3, "n": 4}, {"a": 0, "b": 0, "n": 0}, {"a": "1", "b": 1, "n": 1}, {"b": 1, "n": 1}):
            with self.subTest(v=v):
                p = panel([{"title": "review", "red": "none", "llm": v}])
                self.assertIn("not scored", p)
                self.assertNotIn("LLM score", p)

    def test_judged_stage_without_a_pass_is_still_no_evaluation(self):
        # ⚠A judged stage of a pipeline that never ran carries {why: none}: the column shows, and so does the empty note.
        p = panel([{"title": "build", "catch": None, "red": "none"},
                   {"title": "review", "catch": None, "red": "none", "llm": {"why": "none"}}])
        self.assertIn("LLM judge</th>", p)
        self.assertIn("No evaluation yet", p)
        self.assertNotIn("No evaluation yet", panel([{"title": "review", "red": "none", "llm": {"why": "single"}}]))

    def test_column_hidden_without_llm(self):
        p = panel([{"title": "build", "catch": {"caught": 1, "n": 2}, "red": "pass"}], holdout={"caught": 1, "n": 2})
        self.assertNotIn("LLM judge", p)
        self.assertNotIn("plej", p)
        self.assertEqual(re.search(r"<tr class=pleho>.*?</tr>", p).group(0).count("<td"), 4)   # holdout row keeps its 4 cells

    def test_holdout_row_gets_the_extra_cell(self):
        p = panel(ST, holdout={"caught": 1, "n": 2})
        self.assertEqual(re.search(r"<tr class=pleho>.*?</tr>", p).group(0).count("<td"), 5)

    def test_ko(self):
        p = panel(ST + [{"title": "x", "red": "none", "llm": {"why": "single"}}], lang="ko")
        self.assertIn("LLM 판정</th>", p)
        self.assertIn("LLM 점수 2/4", p)
        self.assertIn("일치 3/4", p)
        self.assertIn("점수 없음", p)
        self.assertIn("한 번만 판정함", p)

    def test_ko_entries_present(self):
        with open(os.path.join(ROOT, "web", "js", "06-i18n-zx-eval.js"), encoding="utf-8") as f:
            ko = f.read()
        keys = ["LLM judge", "LLM score {a}/{n}", "agreement {b}/{n}", "not scored"] + list(WHY.values())
        for k in keys:
            self.assertIn("'%s':" % k, ko)


if __name__ == "__main__":
    unittest.main()
