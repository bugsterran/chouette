"""Gate coverage: plGateCov counts, «No gate» pill on gateless stage cards, «Gates n/m» in the pipeline bar.
Pure functions under node; no live files."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_all, js_fn
from tests._node import node_e

STUBS = """
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const ago = s => s + 's', PL_JUDGED = [], PL_LOW = [];
function plLabTip(x){ return x; }
const I18N = { ko: {} };
"""


def _run(body, lang="en"):
    with open(os.path.join(ROOT, "web", "js", "06-i18n-zs-pl.js"), encoding="utf-8") as fh:
        ko = fh.read()
    src = js_all()
    consts = re.search(r"^const PLG_FAM = [\s\S]*?\};$", src, re.M).group(0)
    consts += "\n" + re.search(r"^const PLG_GFAM[^\n]*$", src, re.M).group(0)
    consts += "\n" + re.search(r"^const PLG_NAMES = [\s\S]*?^PLG_NAMES\.ko = \{\};", src, re.M).group(0)
    fns = "\n".join(js_fn(f) for f in ("T", "TV", "plgShow", "plgBase", "plgFam", "plgColor", "plgHue", "plFlagChips", "plGateCov", "plAgDesc", "plNodeHtml"))
    code = "let LANG = %s;\n" % json.dumps(lang) + STUBS + ko + "\n" + consts + "\n" + fns + "\n" + body
    r = subprocess.run(node_e(code), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode())
    return json.loads(r.stdout)


G = ("{ defaults: { model: 'opus' }, loops: [], nodes: ["
     "{ id: 'a', title: '설계', agent: 'x', ui: { x: 0, y: 0 } },"
     "{ id: 'b', title: '구현', agent: 'x', gate: 'scripts/check.sh --fast', ui: { x: 0, y: 0 } },"
     "{ id: 'c', title: '검증', agent: 'x', gate: 'bash t.sh', ui: { x: 0, y: 0 } },"
     "{ id: 'd', title: '리뷰', agent: 'x', gate: '  ', ui: { x: 0, y: 0 } }] }")


def _bar(ev, lang="en"):
    # plCovEval (shared by Edit plBody and Watch plWatchBody) with the real 48i plEvalCov; ev = the /api/pipelines/eval body or null
    with open(os.path.join(ROOT, "web", "js", "06-i18n-zx-eval.js"), encoding="utf-8") as fh:
        ko = fh.read()
    js = ("const p = {name: 'flow', sha: 'abc', ok: true}, PLS = {proj: '/r'}, PLEVAL_OPEN = '';"
          " function plEnt(){ return { G: %s }; } function plEvalOf(){ return %s; } function plEvalHead(){ return ''; }\n%s\n%s\n%s\n"
          "console.log(JSON.stringify(plCovEval(p, false).html));") % (G, json.dumps(ev), ko, js_fn("plEvalCov"), js_fn("plCovEval"))
    return _run(js, lang=lang)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class GateCoverage(unittest.TestCase):
    def test_counts(self):
        r = _run("const G = %s; console.log(JSON.stringify([plGateCov(G), plGateCov({nodes: []}), plGateCov(null)]));" % G)
        self.assertEqual(r, [{"n": 2, "m": 4}, {"n": 0, "m": 0}, {"n": 0, "m": 0}])

    def test_unverified_pill_only_without_gate(self):
        r = _run("const E = { G: %s }; console.log(JSON.stringify(E.G.nodes.map(n => plNodeHtml(E, n, false, null))));" % G)
        self.assertIn("class=plunv", r[0])
        self.assertIn(">No gate</span>", r[0])   # same word as the «Gate» chip
        self.assertIn('title="No check command runs after this stage — nothing machine-checks it"', r[0])
        self.assertIn('aria-label="No gate — No check command runs after this stage — nothing machine-checks it"', r[0])   # screen readers hear why
        self.assertIn("class=plnc", r[0])   # row shows even with no other chips
        self.assertNotIn("plunv", r[1])
        self.assertNotIn("plunv", r[2])
        self.assertIn("class=plunv", r[3])   # whitespace-only gate is no gate

    def test_unverified_korean(self):
        r = _run("const E = { G: %s }; console.log(JSON.stringify(plNodeHtml(E, E.G.nodes[0], false, null)));" % G, lang="ko")
        self.assertIn(">게이트 없음</span>", r)

    def test_bar_text(self):
        self.assertIn("plGateCov(plEnt(p).G)", js_fn("plCovEval"))   # editor graph count
        en = _bar(None)
        self.assertIn(">Gates 2/4</span>", en)   # no evaluation yet: «Gates», never «Red-checked»
        self.assertIn("machine-checked by a gate command: 2 of 4", en)   # meaning kept in the tooltip
        self.assertNotIn("Red-checked", en)
        self.assertIn("plcovlo", en)   # amber while n < m
        self.assertIn("게이트 2/4", _bar(None, lang="ko"))
        self.assertIn(">Gates 2/4</span>", _bar({"ok": True, "graded": None}))   # unknown graded keeps «Gates»

    def test_bar_names_red_checked(self):   # the server count is red-checked gates, so the chip says so
        ev = {"ok": True, "graded": {"n": 0, "m": 2, "unred": 2}}   # m = stages with a gate, 2 of the 4
        en = _bar(ev)
        self.assertIn('title="Gates that failed on a deliberately broken copy (red check): 0 of 2 gates">Red-checked 0/2</span>', en)
        self.assertNotIn("Gates 0/2", en)
        ko = _bar(ev, lang="ko")
        self.assertIn(">게이트 red 확인 0/2</span>", ko)
        self.assertIn("red 확인): 게이트 2개 중 0개", ko)


    def test_model_line_inherit_reads_session_model(self):
        js = ("const E = { G: { defaults: { model: 'inherit' }, loops: [], nodes: [{ id: 'a', title: 's', agent: 'x', ui: { x: 0, y: 0 } },"
              " { id: 'b', title: 't', agent: 'x', model: 'haiku', ui: { x: 0, y: 0 } }] } };"
              " console.log(JSON.stringify(E.G.nodes.map(n => plNodeHtml(E, n, false, null).match(/<div class=plnm[^>]*>[^<]*/)[0])));")
        en, ko = _run(js), _run(js, lang="ko")
        self.assertEqual(en[0], "<div class=plnm title=\"No model set; the stage uses the session's model\">Session model")
        self.assertEqual(en[1], "<div class=plnm>haiku")                  # an explicit model shows as-is, no tooltip
        self.assertIn(">세션 모델 따름", ko[0])
        self.assertNotIn("inherit", en[0] + ko[0])

    def test_card_desc_wraps_two_lines(self):
        with open(os.path.join(ROOT, "web", "css", "43-pipeline.css"), encoding="utf-8") as fh:
            css = fh.read()
        rule = re.search(r"^\.plnad\{[^}]*\}", css, re.M).group(0)
        self.assertIn("-webkit-line-clamp:2", rule)
        self.assertIn("white-space:normal", rule)
        self.assertNotIn("nowrap", rule)
        self.assertIn("adh = ad ? '<div class=plnad title=\"' + esc(ad) + '\">'", js_fn("plNodeHtml"))   # full text on hover


if __name__ == "__main__":
    unittest.main()
