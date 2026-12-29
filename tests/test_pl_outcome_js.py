"""«Result layer» block of the «Evaluation» panel (48i plEvalOutcome): fact sentences from counts, ko entries for every key.
Pure functions under node; no live files."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_all, js_fn, chouette
from tests._node import node_e

STUBS = """
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const I18N = { ko: {} };
"""

SENT = [
    "Gate: {g} of {m} gates confirmed able to fail",
    "Procedure: {runs} runs, {jump} order violations blocked",
    "Result: {broke} of the newest {n} checked passes broke later",
    "Result: {broke} of the newest {n} checked passes broke later, not checked {u} (no commit {nc} \u00b7 not in history {oh} \u00b7 git did not answer {ng})",
    "Fixed again within 7 days: {cur}% of runs ({ck} of the newest {cn} runs, last 30 days) vs {prev}% ({pk} of the newest {pn} runs, 30 days before)",
    "Fixed again within 7 days: {cur}% of runs ({ck} of the newest {cn} runs, last 30 days), no earlier data",
    "Fixed again within 7 days: no runs in the last 30 days vs {prev}% ({pk} of the newest {pn} runs, 30 days before)",
    "Fixed again within 7 days: not fully checked yet",
    "Result: no pass checked yet",
    "Result: no pass checked, not checked {u} (no commit {nc} \u00b7 not in history {oh} \u00b7 git did not answer {ng})",
    "Review or verify loop-backs: {cur}% of runs ({ck}/{cn}, last 30 days) vs {prev}% ({pk}/{pn}, 30 days before)",
    "Review or verify loop-backs: {cur}% of runs ({ck}/{cn}, last 30 days), no earlier data",
    "Review or verify loop-backs: no runs in the last 30 days vs {prev}% ({pk}/{pn}, 30 days before)",
    "Latest report {date}",
    "No report yet",
]


def _ko():
    with open(os.path.join(ROOT, "web", "js", "06-i18n-zx-eval.js"), encoding="utf-8") as fh:
        return fh.read()


def _run(body, lang="en"):
    src = js_all()
    consts = re.search(r"^const PLE_OC = [\s\S]*?\};$", src, re.M).group(0)
    consts += "\n" + re.search(r"^const plOcPct[^\n]*$", src, re.M).group(0)
    fns = "\n".join(js_fn(f) for f in ("T", "TV", "plEvalOutcome", "plEvalEff"))
    code = "let LANG = %s;\n" % json.dumps(lang) + STUBS + _ko() + "\n" + consts + "\n" + fns + "\n" + body
    r = subprocess.run(node_e(code), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode())
    return json.loads(r.stdout)


EV = ("{ graded: { n: 2, m: 3 }, outcome: { proc: { runs: 9, jump: 1 }, lb: { cur: { n: 8, k: 2 }, prev: { n: 4, k: 2 } },"
      " result: { n: 6, broke: 1, fixed: 2 } }, rep: { date: '2026-10-11', path: '/d/eval/k/reports/2026-10-11.md' } }")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ResultLayer(unittest.TestCase):
    def test_keys_in_js_and_ko(self):
        with open(os.path.join(ROOT, "web", "js", "48i-pipeline-eval.js"), encoding="utf-8") as fh:
            src = fh.read()
        ko = _ko()
        for s in SENT:
            self.assertIn("'" + s + "'", src, s)
            self.assertIn("'" + s + "':", ko, s)

    def test_sentences_en(self):
        h = _run("console.log(JSON.stringify(plEvalOutcome(%s)));" % EV)
        for s in ("Gate: 2 of 3 gates confirmed able to fail", "Procedure: 9 runs, 1 order violations blocked",
                  "Result: 1 of the newest 6 checked passes broke later</li>",
                  "Review or verify loop-backs: 25% of runs (2/8, last 30 days) vs 50% (2/4, 30 days before)",
                  "Latest report 2026-10-11", "<span class=pleocp>/d/eval/k/reports/2026-10-11.md</span>"):
            self.assertIn(s, h)

    def test_r1_r3_unchecked_reasons(self):
        # R3: with uc the unchecked count by reason sits on the result line, without uc the plain line
        o = "{ outcome: { proc: { runs: 5 }, result: { n: 6, broke: 0, unchecked: 3, uc: { nocommit: 1, offlog: 0, git: 2 } } } }"
        en = _run("console.log(JSON.stringify(plEvalOutcome(%s)));" % o)
        self.assertIn("<li>Result: 0 of the newest 6 checked passes broke later, not checked 3"
                      " (no commit 1 \u00b7 not in history 0 \u00b7 git did not answer 2)</li>", en)
        ko = _run("console.log(JSON.stringify(plEvalOutcome(%s)));" % o, "ko")
        self.assertIn("\ucee4\ubc0b \uc5c6\uc74c 1", ko)
        self.assertIn("git \uc751\ub2f5 \uc5c6\uc74c 2", ko)
        plain = _run("console.log(JSON.stringify(plEvalOutcome({ outcome: { result: { n: 4, broke: 1, unchecked: 0 } } })));")
        self.assertIn("<li>Result: 1 of the newest 4 checked passes broke later</li>", plain)
        self.assertNotIn("not checked", plain)
        self.assertNotIn("Fixed again", plain)   # no fx on the body (older server): no line
        # n == 0 with unchecked passes: reasons shown, never «0/0»
        z = "{ outcome: { proc: { runs: 2 }, result: { n: 0, broke: 0, fixed: 0, unchecked: 2, uc: { nocommit: 2, offlog: 0, git: 0 } } } }"
        zen = _run("console.log(JSON.stringify(plEvalOutcome(%s)));" % z)
        self.assertIn("<li>Result: no pass checked, not checked 2 (no commit 2 \u00b7 not in history 0 \u00b7 git did not answer 0)</li>", zen)
        self.assertNotIn("0/0", zen)
        zko = _run("console.log(JSON.stringify(plEvalOutcome(%s)));" % z, "ko")
        self.assertIn("\ucee4\ubc0b \uc5c6\uc74c 2", zko)
        self.assertNotIn("0/0", zko)

    def test_r1_fixed_again_line(self):
        # R1: fx (run ledger, two 30-day windows) renders right after the result line, same choice rule as loop-backs
        def fx(cur, prev):
            return _run("console.log(JSON.stringify(plEvalOutcome({ outcome: { proc: { runs: 9 }, result: { n: 3, broke: 0 },"
                        " fx: { cur: %s, prev: %s }, lb: { cur: { n: 9, k: 1 } } } })));" % (json.dumps(cur), json.dumps(prev)))
        both = fx({"n": 8, "k": 2}, {"n": 4, "k": 1})
        self.assertIn("<li>Result: 0 of the newest 3 checked passes broke later</li><li>Fixed again within 7 days: 25% of runs"
                      " (2 of the newest 8 runs, last 30 days) vs 25% (1 of the newest 4 runs, 30 days before)</li><li>Review or verify loop-backs", both)
        self.assertIn("<li>Fixed again within 7 days: 13% of runs (1 of the newest 8 runs, last 30 days), no earlier data</li>",
                      fx({"n": 8, "k": 1}, {"n": 0, "k": 0}))
        none = fx({"n": 0, "k": 0}, {"n": 4, "k": 1})
        self.assertIn("<li>Fixed again within 7 days: no runs in the last 30 days vs 25% (1 of the newest 4 runs, 30 days before)</li>", none)
        self.assertNotIn("0/0", none)
        self.assertNotIn(" 0%", none)
        self.assertNotIn("Fixed again", fx({"n": 0, "k": 0}, {"n": 0, "k": 0}))   # no runs in either window: no line
        ko = _run("console.log(JSON.stringify(plEvalOutcome({ outcome: { proc: { runs: 9 }, fx: { cur: { n: 8, k: 2 }, prev: { n: 4, k: 1 } } } })));", "ko")
        self.assertIn("7\uc77c \uc548 \ub2e4\uc2dc \uace0\uce68: \uc2e4\ud589 25% (", ko)
        self.assertNotIn("{", ko)

    def test_r1_result_matches_server(self):
        # R1: panel result/fx templates are byte-equal to pl_outcome.OC_SENT, and fx output equals sentences()
        oc = chouette("pl_outcome")
        if "fx" not in oc.OC_SENT:
            self.skipTest("pl_outcome.OC_SENT fx not landed yet")
        with open(os.path.join(ROOT, "web", "js", "48i-pipeline-eval.js"), encoding="utf-8") as fh:
            src = fh.read()
        for k in ("result", "resultu", "result0", "result0u", "fx", "fx1", "fxp", "fxc"):
            self.assertIn(k + ": '" + oc.OC_SENT[k] + "'", src, k)
        for cur, prev in (({"n": 0, "k": 0}, {"n": 4, "k": 1}), ({"n": 8, "k": 1}, {"n": 12, "k": 3}), ({"n": 8, "k": 1}, {"n": 0, "k": 0})):
            o = {"proc": {"runs": 8, "jump": 0}, "fx": {"cur": cur, "prev": prev}, "result": {"n": 1, "broke": 0}}
            want = [x for x in oc.sentences(None, o) if x.startswith("Fixed again")]
            self.assertEqual(len(want), 1)
            h = _run("console.log(JSON.stringify(plEvalOutcome({ outcome: %s })));" % json.dumps(o))
            self.assertIn("<li>" + want[0] + "</li>", h)

    def test_r2_cut_checks_say_so(self):
        # R2: checks cut by the budget: one plain line in the fixed-again place, same text as sentences(); no 0%
        o = {"proc": {"runs": 8, "jump": 0}, "result": {"n": 1, "broke": 0}, "fxcut": True}
        want = [x for x in chouette("pl_outcome").sentences(None, o) if x.startswith("Fixed again")]
        h = _run("console.log(JSON.stringify(plEvalOutcome({ outcome: %s })));" % json.dumps(o))
        self.assertIn("broke later</li><li>" + want[0] + "</li>", h)
        self.assertEqual(h.count("Fixed again"), 1)

    def test_loopback_matches_server(self):
        # R3: panel template and output equal pl_outcome.OC_SENT / sentences() for the same counts (R1/R2 text)
        oc = chouette("pl_outcome")
        with open(os.path.join(ROOT, "web", "js", "48i-pipeline-eval.js"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("lb: '" + oc.OC_SENT["lb"] + "'", src)
        self.assertIn("lb0: '" + oc.OC_SENT["lb1"] + "'", src)
        self.assertIn("lbp: '" + oc.OC_SENT["lbp"] + "'", src)
        for cur, prev in (({"n": 0, "k": 0}, {"n": 4, "k": 1}), ({"n": 8, "k": 1}, {"n": 12, "k": 3}), ({"n": 8, "k": 1}, {"n": 0, "k": 0})):
            o = {"proc": {"runs": 8, "jump": 0}, "lb": {"cur": cur, "prev": prev}, "result": {"n": 1, "broke": 0, "fixed": 0}}
            want = oc.sentences(None, o)[-1]
            h = _run("console.log(JSON.stringify(plEvalOutcome({ outcome: %s })));" % json.dumps(o))
            self.assertIn("<li>" + want + "</li>", h)
        self.assertEqual(want, "Review or verify loop-backs: 13% of runs (1/8, last 30 days), no earlier data")

    def test_no_recent_runs_is_not_zero(self):
        # C2: cur n=0 with earlier runs -> «no runs in the last 30 days», never «0% (0/0)»
        # result n == 0 too: the result line says «no pass checked yet», never «0/0»
        o = "{ outcome: { proc: { runs: 4 }, lb: { cur: { n: 0, k: 0 }, prev: { n: 4, k: 1 } } } }"
        en = _run("console.log(JSON.stringify(plEvalOutcome(%s)));" % o)
        self.assertIn("<li>Review or verify loop-backs: no runs in the last 30 days vs 25% (1/4, 30 days before)</li>", en)
        self.assertIn("<li>Result: no pass checked yet</li>", en)
        self.assertNotIn("0/0", en)
        ko = _run("console.log(JSON.stringify(plEvalOutcome(%s)));" % o, "ko")
        self.assertIn("최근 30일 실행 없음", ko)
        self.assertNotIn("0/0", ko)

    def test_ko_and_fallbacks(self):
        h = _run("console.log(JSON.stringify(plEvalOutcome(%s)));" % EV, "ko")
        self.assertIn("결과 층", h)
        self.assertIn("실행 9회", h)
        r = _run("console.log(JSON.stringify([plEvalOutcome({ outcome: { proc: { runs: 3 }, lb: { cur: { n: 3, k: 1 }, prev: { n: 0, k: 0 } } } }),"
                 " plEvalOutcome({ outcome: { proc: { runs: 2 } } }), plEvalOutcome({}), plEvalOutcome(null),"
                 " plEvalOutcome({ outcome: { proc: { runs: 0 }, result: { n: 0 } } })]));")
        self.assertIn("33% of runs (1/3, last 30 days), no earlier data", r[0])   # R2
        self.assertIn("No report yet", r[0])
        self.assertNotIn("loop-backs", r[1])   # no runs in either window
        self.assertEqual(r[2:], ["", "", ""])   # no runs and no passes: block hidden

    def test_b19_no_gate_line_without_gates(self):
        # m 0 (no gated stage) or no graded body: no gate line, never «0 of 0»
        r = _run("console.log(JSON.stringify([{n: 0, m: 0}, null, {n: 0, m: 2}].map(g =>"
                 " plEvalOutcome({ graded: g, outcome: { proc: { runs: 2 } } }))));")
        self.assertNotIn("Gate:", r[0] + r[1])
        self.assertIn("<li>Procedure: 2 runs", r[0])
        self.assertIn("<li>Gate: 0 of 2 gates confirmed able to fail</li>", r[2])

    def test_c6_median_tokens_names_known_runs(self):
        cell = lambda e: _run("console.log(JSON.stringify(plEvalEff({ a: %s })));" % json.dumps(e)).split("<td>")[3]
        self.assertEqual(cell({"n": 126, "sec": 1, "tok": 900, "tn": 5}), "900 <span class=pleci>5 of 126 runs known</span></td>")
        self.assertEqual(cell({"n": 3, "sec": 1, "tok": 900, "tn": 3}), "900</td>")
        self.assertEqual(cell({"n": 3, "sec": 1, "tok": 900}), "900</td>")                    # older body without tn
        self.assertEqual(cell({"n": 3, "sec": 1, "tok": None, "tn": 0}), "\u2014</td>")   # all unknown: a dash only
        h = _run("console.log(JSON.stringify(plEvalEff({ impl: { n: 1, sec: null, tok: null, tn: 0 } }, {})));")
        self.assertIn("<td>impl</td><td>\u2014</td><td>\u2014</td>", h)   # b17: unknown stage time, not 0s
        last = lambda s: _run("console.log(JSON.stringify(plEvalEff({ a: { n: 1, sec: 1, tok: 9 } }, { last: { tok: 9, sec: %s } })));" % s)
        self.assertIn("Last run: 9 · \u2014", last("null"))
        self.assertNotIn("\u2014</div>", last("0"))   # a real 0 stays a time

    def test_p8_median_time_names_known_runs(self):
        cell = lambda e: _run("console.log(JSON.stringify(plEvalEff({ a: %s })));" % json.dumps(e)).split("<td", 3)[2]
        self.assertEqual(cell({"n": 9, "sec": 5, "sn": 1, "tok": 1, "tn": 9}),
                         ' title="1 of 9 runs known">5s <span class=pleci>1 of 9 runs known</span></td>')
        self.assertEqual(cell({"n": 9, "sec": 5, "sn": 9, "tok": 1, "tn": 9}), ' title="9 of 9 runs known">5s</td>')
        self.assertEqual(cell({"n": 9, "sec": None, "sn": 0, "tok": 1, "tn": 9}), ' title="0 of 9 runs known">\u2014</td>')
        self.assertEqual(cell({"n": 9, "sec": 5, "tok": 1, "tn": 9}), ">5s</td>")                 # older body without sn

    def test_stage_cost_block(self):
        # R3: table under «Result layer», hidden without eff, titles escaped, unknown tokens a dash
        h = _run("console.log(JSON.stringify([plEvalOutcome(%s), plEvalOutcome(Object.assign({}, %s, { outcome: { proc: { runs: 2 },"
                 " eff: { '<b>x': { n: 2, sec: 30, tok: null, tn: 0 }, impl: { n: 3, sec: 61, tok: 1500, tn: 3 } } } }))]));" % (EV, EV))
        self.assertNotIn("pleeff", h[0])
        self.assertIn("<table class=pleeff>", h[1])
        self.assertIn("Stage cost (last 30 days)", h[1])
        self.assertIn("&lt;b>x", h[1])
        self.assertNotIn("<b>x", h[1])
        self.assertIn("<td>30s</td><td>\u2014</td><td>\u2014</td><td>2</td>", h[1])   # R1: no cost -> share a dash
        self.assertIn("<td>1500</td><td>\u2014</td><td>3</td>", h[1])
        self.assertNotIn("pleeffs", h[1])
        for k in ("Stage cost (last 30 days)", "Median time", "Median tokens"):
            self.assertIn("'" + k + "':", _ko(), k)

    def test_stage_cost_share_and_summary(self):
        # R1-R3: share column, median per run (hidden at mn 0), last run (dash for unknown tokens), titles escaped
        eff = "{ '<b>x': { n: 2, sec: 30, tok: null, tn: 0 }, impl: { n: 3, sec: 61, tok: 1500, tn: 3 } }"
        r = _run("console.log(JSON.stringify(["
                 " plEvalEff(%s, { share: { impl: 100 }, med: 1500, mn: 3, last: { tok: 1500, sec: 61 } }),"
                 " plEvalEff(%s, { share: {}, med: null, mn: 0, last: { tok: null, sec: 30 } }),"
                 " plEvalEff({}, { share: { impl: 100 }, med: 1500, mn: 3, last: { tok: 1, sec: 1 } })]));" % (eff, eff))
        self.assertIn("<td>1500</td><td>100%</td><td>3</td>", r[0])
        self.assertIn("<td>\u2014</td><td>\u2014</td><td>2</td>", r[0])   # stage missing from share
        self.assertIn("Median per run: 1500 tokens (3 runs)", r[0])
        self.assertIn("Last run: 1500 \u00b7 61s", r[0])
        self.assertIn("&lt;b>x", r[0])
        self.assertNotIn("<b>x", r[0])
        self.assertIn("<td>1500</td><td>\u2014</td><td>3</td>", r[1])   # empty share
        self.assertNotIn("Median per run", r[1])   # mn 0: never a 0 median
        self.assertIn("Last run: \u2014 \u00b7 30s", r[1])
        self.assertEqual(r[2], "")   # no eff: whole block gone
        ko = _ko()
        # "Share" already has a ko entry in 05a-i18n-en.js; a second one fails i18n_check as a duplicate.
        for k in ("Median per run: {tok} tokens ({n} runs)", "Last run: {tok} \u00b7 {dur}"):
            self.assertIn("'" + k + "':", ko, k)
        h = _run("console.log(JSON.stringify(plEvalOutcome({ outcome: { proc: { runs: 2 }, eff: { impl: { n: 1, sec: 5, tok: 9, tn: 1 } },"
                 " cost: { share: { impl: 100 }, med: 9, mn: 1, last: { tok: 9, sec: 5 } } } })));", "ko")
        self.assertIn("<th>Share</th>", h)   # harness loads only the eval dictionary; its ko lives in 05a
        self.assertIn("100%", h)

    def test_escapes_report_path(self):
        h = _run("console.log(JSON.stringify(plEvalOutcome({ outcome: { result: { n: 1 } }, rep: { date: '<b>', path: '<i>' } })));")
        self.assertNotIn("<i>", h)
        self.assertIn("&lt;i", h)


if __name__ == "__main__":
    unittest.main()
