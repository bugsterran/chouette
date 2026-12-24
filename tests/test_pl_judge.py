"""LLM judge column data (chouette/pl_judge.py, R3/R4): a/b/n from the ledger's jd, unknown is never a number. No live files."""
import json
import os
import shutil
import tempfile
import unittest

from tests._load import chouette

J = chouette("pl_judge")
OC = chouette("pl_outcome")
ST = chouette("pl_outcome_store")
V = chouette("pl_eval_view")
NOW = 2_000_000_000.0
STAGES = [{"title": "build", "agent": "a"}, {"title": "review", "agent": "r", "judge": {"rubric": ".claude/rubrics/r.json", "agent": "j"}}]
IDS = ["cites-lines", "no-scope-creep", "tests-named", "risk-noted"]


def jd(a, b, ids=IDS):
    return {"review": {"ids": ids, "a": a, "b": b}}


class JudgeLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pl-judge-")
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        self._saved = [(ST, "OC_EVAL_DIR", ST.OC_EVAL_DIR), (J, "_now", J._now)]
        ST.OC_EVAL_DIR = os.path.join(self.tmp, "eval")
        J._now = lambda: NOW

    def tearDown(self):
        for m, k, v in self._saved:
            setattr(m, k, v)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rows):
        p = OC._ledger_path(OC.repo_key(self.proj))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for r in rows:
                f.write((r if isinstance(r, str) else json.dumps(r)) + "\n")

    def row(self, end, a, b, name="flow", t0=None, ids=IDS):
        return {"name": name, "t0": t0 or end - 100, "end": end, "jd": jd(a, b, ids)}

    def test_contract_literals(self):
        # Shared with hooks/pl_flow.py (slice s1): same why codes and rubric id rule.
        self.assertEqual(J.JD_WHY, ("missing", "malformed", "running", "rubric"))
        self.assertEqual(J.JD_ID.pattern, "[a-z0-9-]{1,32}")

    def test_r3_counts(self):
        # R3: a = items both passes marked y, b = items with the same answer in both passes, n = rubric items
        self.write([self.row(NOW - 50, "yyny", "ynnn")])
        self.assertEqual(J.judge(self.proj, "flow", STAGES), {"review": {"a": 1, "b": 2, "n": 4}})

    def test_r3_newest_row_in_window_and_other_pipelines_ignored(self):
        self.write([self.row(NOW - 31 * 86400, "yyyy", "yyyy"),           # outside the 30-day window
                    self.row(NOW - 500, "nnnn", "nnnn"),
                    self.row(NOW - 100, "yyyy", "yyny"),                  # newest of this pipeline
                    self.row(NOW - 10, "nnnn", "yyyy", name="other"),     # another pipeline
                    {"name": "flow", "t0": NOW - 40, "end": NOW - 5}])    # newer row without jd: not judged
        self.assertEqual(J.judge(self.proj, "flow", STAGES)["review"], {"a": 3, "b": 3, "n": 4})

    def test_r3_dedupe_later_close_wins(self):
        self.write([self.row(NOW - 100, "yyyy", "yyyy", t0=NOW - 900),
                    self.row(NOW - 100, "yyyy", "nnnn", t0=NOW - 900)])   # same (name, t0): one run, the later row wins
        self.assertEqual(J.judge(self.proj, "flow", STAGES)["review"], {"a": 0, "b": 0, "n": 4})

    def test_b18_renamed_pipeline_keeps_its_judge(self):
        self.write([self.row(NOW - 100, "yyyy", "yyny", name="old-flow")])
        self.assertEqual(J.judge(self.proj, "flow", STAGES)["review"], {"why": "none"})
        with open(OC._alias_path(OC.repo_key(self.proj)), "w", encoding="utf-8") as f:
            json.dump({"old-flow": "flow"}, f)
        self.assertEqual(J.judge(self.proj, "flow", STAGES)["review"], {"a": 3, "b": 3, "n": 4})

    def test_b17_later_close_wins_in_either_file_order(self):
        self.write([self.row(NOW - 100, "yyyy", "yyyy", t0=NOW - 900), self.row(NOW - 300, "nnnn", "nnnn", t0=NOW - 900)])
        self.assertEqual(J.judge(self.proj, "flow", STAGES)["review"], {"a": 4, "b": 4, "n": 4})

    def test_r3_only_judged_stages(self):
        self.write([self.row(NOW - 50, "yyyy", "yyyy")])
        self.assertEqual(list(J.judge(self.proj, "flow", STAGES)), ["review"])
        self.assertEqual(J.judge(self.proj, "flow", [{"title": "build"}]), {})

    def assert_why(self, why):
        out = J.judge(self.proj, "flow", STAGES)["review"]
        self.assertEqual(out, {"why": why})
        self.assertFalse(any(k in out for k in ("a", "b", "n")))   # R4: never a number

    def test_r4_none_without_rows(self):
        self.assert_why("none")                                     # no ledger file
        self.write([self.row(NOW - 40 * 86400, "yyyy", "yyyy")])
        self.assert_why("none")                                     # only outside the window

    def test_r4_single_pass(self):
        self.write([{"name": "flow", "t0": NOW - 99, "end": NOW - 50, "jd": {"review": {"ids": IDS, "a": "yyyy"}}}])
        self.assert_why("single")

    def test_r4_stored_why_codes(self):
        for why in J.JD_WHY:
            with self.subTest(why=why):
                self.write([self.row(NOW - 50, "yyyy", why)])
                self.assert_why(why)
                self.write([self.row(NOW - 50, why, "yyyy")])
                self.assert_why(why)

    def test_r4_malformed_stored_values(self):
        for a, b, ids in (("yyy", "yyyy", IDS), ("yyyx", "yyyy", IDS), ("YYYY", "yyyy", IDS), (4, "yyyy", IDS),
                          ("yy", "yy", ["Bad Id", "ok"]), ("", "", []), ("yy", "yy", ["dup", "dup"]), ("yyyy", "yyyy", None)):
            with self.subTest(a=a, b=b, ids=ids):
                self.write([self.row(NOW - 50, a, b, ids=ids)])
                self.assert_why("malformed")

    def test_r4_junk_lines_skipped(self):
        self.write(["not json", json.dumps({"name": "../x", "end": NOW}), self.row(NOW - 50, "yyyy", "yyyy")])
        self.assertEqual(J.judge(self.proj, "flow", STAGES)["review"], {"a": 4, "b": 4, "n": 4})

    def test_r3_body_llm_only_on_judged_stage(self):
        b = V.body("flow", ["build", "review"], None, None, None, "", llm={"review": {"a": 1, "b": 3, "n": 4}})
        st = {s["title"]: s for s in b["stages"]}
        self.assertNotIn("llm", st["build"])
        self.assertEqual(st["review"]["llm"], {"a": 1, "b": 3, "n": 4})
        self.assertIsNone(st["review"]["catch"])                    # kept apart from catch / gates
        self.assertIsNone(b["graded"])

    def test_r4_body_cleans_bad_shapes(self):
        for v in ({"a": 5, "b": 3, "n": 4}, {"a": 1, "b": 1, "n": 0}, {"why": "other"}, {"a": True, "b": 1, "n": 1}, "x"):
            with self.subTest(v=v):
                b = V.body("flow", ["review"], None, None, None, "", llm={"review": v})
                self.assertEqual(b["stages"][0]["llm"], {"why": "malformed"})
        b = V.body("flow", ["review"], None, None, None, "", llm={"review": {"why": "running", "a": 3}})
        self.assertEqual(b["stages"][0]["llm"], {"why": "running"})
        self.assertNotIn("llm", V.body("flow", ["review"], None, None, None, "")["stages"][0])


if __name__ == "__main__":
    unittest.main()
