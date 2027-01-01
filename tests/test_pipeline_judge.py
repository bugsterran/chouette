"""Stage `judge` (two read-only judge passes on a stage report): rubric files, the chouette-change wiring, schema checks,
canvas round trip and the judge agent contract. Repo config files only (no live data, clock or network)."""
import copy
import json
import os
import re
import shutil
import unittest

from tests import test_pl_flow_verdict as V
from tests._load import ROOT, chouette
from tests.test_pipeline_schema_mirror import BASE, _runner

PS = chouette("pipeline_schema")
PL = chouette("pipeline")
FORM = V.H.plf_form
RUBRICS = {"설계": ".claude/rubrics/chouette-design.json", "리뷰-찾기": ".claude/rubrics/chouette-review.json"}
WANT_IDS = {"설계": ["slice-r-ids", "files-disjoint", "tests-cite-r", "screen-widths", "rules-named", "risk-traps"],
            "리뷰-찾기": ["file-line", "scenario", "diff-excerpt", "in-diff-only", "no-nits", "verdict-consistent"]}
J = {"rubric": ".claude/rubrics/chouette-design.json", "agent": "chouette-judge", "model": "opus"}


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class Rubrics(unittest.TestCase):
    def test_r5_rubric_files(self):
        for title, rel in RUBRICS.items():
            R = json.loads(_read(rel))
            self.assertEqual(sorted(R), ["items", "v"], rel)
            self.assertEqual(R["v"], 1, rel)
            ids = [it["id"] for it in R["items"]]
            self.assertTrue(4 <= len(ids) <= 6, rel)
            self.assertEqual(len(set(ids)), len(ids), rel)
            self.assertEqual(ids, WANT_IDS[title], rel)   # stable ids: stored scores are keyed by them
            for it in R["items"]:
                self.assertEqual(sorted(it), ["id", "text"], rel)
                self.assertRegex(it["id"], r"^[a-z0-9-]{1,32}$")
                self.assertTrue(0 < len(it["text"].strip()) <= 300, it["id"])
                self.assertFalse(re.search(r"[가-힣]", it["text"]), it["id"])   # AI-read file: English

    def test_r5_change_pipeline_points_at_rubrics(self):
        P = json.loads(_read(".claude/pipelines/chouette-change.json"))
        got = {s["title"]: s.get("judge") for s in P["stages"] if "judge" in s}
        self.assertEqual(sorted(got), sorted(RUBRICS))
        for title, rel in RUBRICS.items():
            self.assertEqual(got[title], {"rubric": rel, "agent": "chouette-judge", "model": "opus"}, title)
        self.assertEqual(PS.validate(P, "chouette-change"), [])

    def test_r3_accepted_risk_needs_reason(self):
        items = json.loads(_read(RUBRICS["설계"]))["items"]
        text = next(it["text"] for it in items if it["id"] == "risk-traps")
        self.assertIn("written as accepted with the reason", text)
        self.assertIn('a bare "no guard" is n', text)
        risk = re.search(r"(?m)^RISK: .*$", _read(".claude/agents/chouette-designer.md")).group(0)
        self.assertIn("— accepted: <reason>»", risk)
        self.assertIn("a bare «no guard» is not enough", risk)

    def test_tests_cite_r_covers_risk_guards(self):
        # A test asked for only in a RISK line carried no R id: the designer must list it under TESTS too.
        spec = _read(".claude/agents/chouette-designer.md")
        tests = re.search(r"(?m)^TESTS: .*$", spec).group(0)
        self.assertIn("«R<n> — <test file::name>: <what it asserts>»", tests)
        self.assertIn("one asked for anywhere else (task, RISK, SCREEN) has its line here too", tests)
        risk = re.search(r"(?m)^RISK: .*$", spec).group(0)
        self.assertIn("that test also has its R<n> line under TESTS", risk)

    def test_r3_rubric_matches_form_gate(self):
        # One rule, two readers: what the judge scores «y» is what hooks/plf_form.py lets through.
        items = {it["id"]: it["text"] for it in json.loads(_read(RUBRICS["리뷰-찾기"]))["items"]}
        self.assertEqual(list(items), WANT_IDS["리뷰-찾기"])
        self.assertIn("file:line", items["file-line"])
        for w in ("outside backticks", '"rule N"', "AGENTS.md", '"input -> wrong result"'):
            self.assertIn(w, items["scenario"])
        for w in ("in backticks or a code fence", "the file:line itself is not an excerpt"):
            self.assertIn(w, items["diff-excerpt"])
        for why in ("rule 3", "AGENTS.md", "empty list -> crash"):
            self.assertTrue(FORM._full("chouette/a.py:12 | %s | `x = rows[0]`" % why), why)
        for bad in ("chouette/a.py | rule 3 | `x = rows[0]`",             # no line
                    "chouette/a.py:12 | looks wrong | `x = rows[0]`",     # no rule or scenario
                    "chouette/a.py:12 | looks wrong | `a -> b  # rule 3`",   # the reason only in backticks
                    "chouette/a.py:12 | rule 3 | x = rows[0]",            # excerpt not quoted
                    "`chouette/a.py:12` | rule 3 | no excerpt"):          # the location is not an excerpt
            self.assertFalse(FORM._full(bad), bad)
        fenced = "BLOCKING:\n- chouette/a.py:12 | rule 3 | see below\n```\nx = rows[0]\n```\nNONBLOCKING:\n- none"
        self.assertEqual((len(FORM._items(fenced)), FORM._form_bad(fenced)), (1, 0))

    def test_r5_rubrics_not_gitignored(self):
        # ⚠`.claude/*` is ignored; without this exception a clean clone has no rubric files
        lines = [ln.strip() for ln in _read(".gitignore").splitlines()]
        self.assertIn(".claude/*", lines)
        self.assertIn("!.claude/rubrics/", lines)
        self.assertGreater(lines.index("!.claude/rubrics/"), lines.index(".claude/*"))


class Schema(unittest.TestCase):
    def _errs(self, judge):
        P = copy.deepcopy(BASE)
        P["stages"][1]["judge"] = judge
        return PS.validate(P, "x")

    def test_r1_accepts(self):
        self.assertEqual(self._errs(dict(J)), [])
        self.assertEqual(self._errs({"rubric": ".claude/rubrics/a.json", "agent": "Explore", "effort": "low"}), [])

    def test_r1_refuses(self):
        msg = "stages[1].judge: {rubric: .claude/rubrics/<name>.json, agent, model?, effort?}"
        for j in ({"rubric": "rubrics/a.json", "agent": "j"}, {"rubric": ".claude/rubrics/a.json", "agent": "j", "order": "a"},
                  {"rubric": ".claude/rubrics/a.json"}, {"rubric": ".claude/rubrics/a.yaml", "agent": "j"}):
            self.assertEqual(self._errs(j), [msg], j)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_r1_same_message_in_runner(self):
        P = copy.deepcopy(BASE)
        P["stages"][1]["judge"] = {"rubric": ".claude/rubrics/a.json", "agent": "j", "x": 1}
        self.assertEqual(_runner([["x", P]])[0], PS.validate(P, "x"))

    def test_dump_inlines_judge(self):
        P = copy.deepcopy(BASE)
        P["stages"][0]["judge"] = dict(J)
        self.assertIn('\n      "judge": { "rubric": ".claude/rubrics/chouette-design.json", "agent": "chouette-judge", "model": "opus" }\n',
                      PS.dump(P))


class CanvasRoundTrip(unittest.TestCase):
    def test_stage_row_keeps_judge(self):
        self.assertEqual(PL._stage_row({"title": "설계", "agent": "a", "task": "t", "judge": dict(J)})["judge"], J)

    def test_save_keeps_judge_and_order(self):
        P = copy.deepcopy(BASE)
        P["stages"][0]["judge"] = dict(J)
        rows = [PL._stage_row(s) for s in P["stages"]]
        new = PL._replace(P, {"stages": rows})
        self.assertEqual(new["stages"], P["stages"])
        rows = [{"title": "설계", "agent": "Explore", "judge": dict(J), "ui": {"x": 1, "y": 2}}]   # a stage gaining judge: before ui
        self.assertEqual(list(PL._replace(P, {"stages": rows})["stages"][0]), ["title", "agent", "judge", "ui"])

    def test_js_keys_keep_judge(self):
        src = _read("web/js/48c-pipeline-graph.js")
        keys = re.search(r"^const PLG_KEYS = (\[[^\]]*\])", src, re.M).group(1)
        self.assertIn("'judge'", keys)
        self.assertLess(list(PL.STAGE_KEYS).index("judge"), list(PL.STAGE_KEYS).index("ui"))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_js_graph_round_trip(self):
        from tests.test_pipeline_graph import _js
        P = {"name": "d", "defaults": {"model": "inherit", "retry": 0},
             "stages": [{"title": "설계", "agent": "a", "judge": J}, {"title": "구현", "agent": "b"}]}
        st = _js("const G = plgFrom(%s); console.log(JSON.stringify(plgStages(G, plgOrder(G).order)));" % json.dumps(P))
        self.assertEqual(st[0]["judge"], J)
        self.assertNotIn("judge", st[1])


class JudgeAgent(unittest.TestCase):
    def test_r1_read_only_and_contract(self):
        md = _read(".claude/agents/chouette-judge.md")
        fm = md.split("---")[1]
        self.assertRegex(fm, r"(?m)^name: chouette-judge$")
        self.assertEqual(re.search(r"(?m)^tools: (.*)$", fm).group(1).strip(), "Read, Grep, Glob")
        self.assertRegex(fm, r"(?m)^model: opus$")
        self.assertIn("JUDGE: <id>=y|n <id>=y|n ...", md)
        self.assertIn("every rubric id exactly once", md)
        for w in ("forward", "reverse"):
            self.assertIn(w, md)


if __name__ == "__main__":
    unittest.main()
