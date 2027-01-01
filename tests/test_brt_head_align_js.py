"""`.brt` tables (46 Tokens tab, 47b hnRules, 47j hnCostEv): a head cell has `brv` (right-aligned) exactly where its column's cells do."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_saver_quota_js import i18n, jconst

FNS = ("fmtTok", "fmtMoney", "fmtPct", "tkCost", "tkNone", "tkTot", "tkDailyTable", "tkRange", "tkProjIdx", "tkModels", "tkPlat",
       "tkAgentCost", "paintToken", "hnRules", "hnCostRows", "hnCostEv")

STUBS = r"""
const BOX = {innerHTML: ''}, document = {getElementById: () => BOX, addEventListener: () => {}};
const wkc = i => '#c' + i, tkBar = () => '', tkMix = () => '', tkTrend = () => '', wkTab = () => '', tbSet = () => {}, loadWkRange = () => {};
const WKRANGE = 7, WKR_DESC = {7: 'Last 7 days'}, WKR_LABEL = {1: 'D', 7: 'W', 30: 'M'}, SCOPE_PC_TIP = 'tip', burnLim = () => 1000;
const EXTU = {cx: {tok: 1, cost: 1}}, SESS = [], aiLogo = () => '', platName = p => p, extRateDetail = () => '', extCostTip = () => '', extCostStr = () => '';
const agoAt = () => '', agoSec = () => '', stamp = () => '', plStrip = s => s;
const hnVdCls = () => '', hnVdAttr = () => '', hnVdRow = () => '', hnStg = s => s, hnWhen = () => 't', hnCostDur = () => 'd', hnCostByTxt = () => 'b';
"""

BODY = r"""
const t = {name: 'a', tok: 5, cost: 1}, T0 = 1700000000;
let WKR = {at: 1, days: 1, rows: [t], total: 5, today: 'd', daily: [{d: '2026-10-13', tok: 5, cost: 1, top: [t]}], models: [t, t]};
const WKU = {at: 1, today: 'd', daily: [{d: 'd', tok: 5, cost: 1}],
  agc: {at: 1, ms: 1, sub: 1, subtok: 1, all: 1, n: 1, types: 1, rows: [{type: 'e', n: 1, tok: 1, cost: 1, avg: 1, last: T0}]},
  burn: {at: T0, min: 60, tot: 5, win: 1, rows: [{name: 'a', ctx: 1, req: 1, med: 1, per: 1, pctx: 1}],
         subs: [{type: 'e', req: 1, proj: 'a', desc: 'x'}], sess: [{proj: 'a', id: 'i', born: T0, win: 1}]}};
mainView = 'token';
paintToken();
R.tokens = BOX.innerHTML;
R.rules = hnRules([{order: 1, path: 'p', size: 1}]);
const c = {ev: {blocked: [{code: 'j', stage: 's', ts: 1, dur_ms: 1}], overridden: [{code: 'j', stage: 's', ts: 1, dur_ms: 1, by: 'stop'}]}};
R.cost = hnCostEv(c, 'blocked') + hnCostEv(c, 'overridden');
"""


def cols(tr, tag):
    """[right-aligned?] per cell of one row."""
    return ["brv" in re.findall(r'class="?([\w ]+)', a)[0].split() if "class=" in a else False
            for a in re.findall(r"<%s\b([^>]*)>" % tag, tr)]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class BrtHeadAlign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = (STUBS + i18n() + "\n" + jconst("esc") + "\n" + jconst("WKDN_EN") + "\n" + "\n".join(js_fn(f) for f in FNS)
               + "\nconst R = {};\nLANG = 'en';\n" + BODY + "\nprocess.stdout.write(JSON.stringify(R));")
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def check(self, html, n):
        tabs = re.findall(r'<table class="?brt\b.*?</table>', html, re.S)
        self.assertEqual(len(tabs), n)
        for t in tabs:
            head, body = t.split("<tbody>")
            th = cols(head, "th")
            self.assertIn(True, th, head)
            for tr in body.split("<tr")[1:]:
                self.assertEqual(cols(tr, "td"), th, head)

    def test_tokens_tab(self):
        # platform, models, daily, projects, burn, subagents, agent cost, compaction window
        self.check(self.R["tokens"], 8)

    def test_rules(self):
        self.check(self.R["rules"], 1)

    def test_gate_cost_evidence(self):
        self.check(self.R["cost"], 2)


if __name__ == "__main__":
    unittest.main()
