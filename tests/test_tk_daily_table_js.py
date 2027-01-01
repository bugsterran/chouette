"""Tokens tab «Daily» table (web/js/46-tokens-tab.js tkDailyTable/tkTot/tkRange): newest first, one row per day,
zero day «–», today's tokens equal the trend's last point (live share included), names escaped, redrawn per WKR."""
import json
import os
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests.test_saver_quota_js import i18n, jconst
from tests._node import node_e

FNS = ("fmtTok", "fmtMoney", "fmtPct", "tkCost", "tkNone", "tkTot", "tkDailyTable", "tkTrend", "tkRange")

STUBS = r"""
var document = {getElementById: () => null, addEventListener: () => {}};
const thc = (a, b) => a, wkc = i => '#c' + i, tkBar = () => '', tkMix = () => '', tkModels = () => '';
const loadWkRange = () => {}, WKRANGE = '7', WKR_DESC = {'7': 'Last 7 days'}, SCOPE_PC_TIP = 'tip';
let WKR = null, WKU = null, TKTR = null;
"""


def run(body, fns=FNS, stubs=STUBS):
    src = (stubs + i18n() + "\n" + jconst("esc") + "\n" + jconst("WKDN_EN") + "\n"
           + "\n".join(js_fn(f) for f in fns)
           + "\nconst R = {};\nLANG = 'en';\n" + body + "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class DailyTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = run(r"""
const mk = (today, last) => ({at: 100, today: today, days: 3, liveAdd: 1200, rows: [], total: 0,
  daily: [{d: '2026-10-13', tok: 2000, cost: 1.5, top: [{name: 'a<b>', tok: 1500}, {name: 'c', tok: 400}, {name: 'z', tok: 100}]},
          {d: '2026-10-14', tok: 0, cost: 0},
          {d: today, tok: last, cost: 3, top: [{name: 'c', tok: last}]}]});
WKR = mk('2026-10-15', 7000);
WKU = {at: 100, liveAdd: 2000};          // same `at` -> the WKU live share wins (as in tkRange)
const h = tkRange();
R.h = h;
R.rows = (h.match(/<tbody>[\s\S]*?<\/tbody>/g) || []).filter(x => x.includes('<s>Thu</s>') || x.includes('<s>Wed</s>') || x.includes('<s>Tue</s>'))[0];
R.tot = TKTR.tot;
WKU = null;
R.h2 = tkRange();
WKR = mk('2026-10-16', 7000); WKR.daily.unshift({d: '2026-10-12', tok: 10, cost: 0});
R.h3 = tkRange();
""")

    def test_order_and_count(self):
        rows = self.R["rows"]
        trs = rows.split("<tr")[1:]
        self.assertEqual(len(trs), 3)
        self.assertIn("10/15", trs[0])
        self.assertIn("10/14", trs[1])
        self.assertIn("10/13", trs[2])
        self.assertIn("<s>Thu</s>", trs[0])
        self.assertIn('class="brt tkdt"', self.R["h"])
        self.assertIn("class=today", trs[0])

    def test_zero_day(self):
        tr = self.R["rows"].split("<tr")[1:][1]
        self.assertIn("<td class=brv>0</td>", tr)
        self.assertIn("<td class=tkdtp>–</td>", tr)

    def test_today_matches_chart(self):
        tot = self.R["tot"]
        self.assertEqual(tot[-1], 9000)
        tr = self.R["rows"].split("<tr")[1:][0]
        self.assertIn("<td class=brv>9K</td>", tr)
        self.assertIn('title="Cost excludes the live share since the last count"', tr)
        self.assertNotIn("title=", self.R["rows"].split("<tr")[1:][2])

    def test_wkr_live_when_at_differs(self):
        self.assertIn("<td class=brv>8K</td>", self.R["h2"])
        self.assertNotIn("<td class=brv>9K</td>", self.R["h2"])

    def test_names_escaped_top_two(self):
        tr = self.R["rows"].split("<tr")[1:][2]
        self.assertIn("a&lt;b&gt; <s>2K</s> · c <s>400</s>", tr)
        self.assertNotIn("a<b>", self.R["h"])
        self.assertNotIn(">z <s>", tr)

    def test_long_project_name_is_cut_with_the_full_name_in_the_tooltip(self):
        R = run(r"""
WKR = {at: 1, today: '2026-10-15', days: 1, total: 5, rows: [{name: 'p'.repeat(60) + '"<b', tok: 5, cost: 1}], daily: [{d: '2026-10-15', tok: 5, cost: 1}]};
R.h = tkRange();
""")
        full = "p" * 60 + "&quot;&lt;b"
        self.assertIn('<table class="brt rtpj">', R["h"])      # the ellipsis rule of the Insights project table
        self.assertIn('<td class=brn title="%s"><span style="color:#c0">■</span> %s</td>' % (full, full), R["h"])
        with open(os.path.join(ROOT, "web", "css", "40-tokens.css"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"\.brt\.rtpj \.brn\{max-width:0;[^}]*text-overflow:ellipsis")

    def test_unpriced_day_dash_and_note(self):
        R = run(r"""
const day = (d, tok, cost, unp) => ({d, tok, cost, unp, top: []});
WKR = {at: 1, today: '2026-10-15', days: 3, unp: 5000, total: 9000, rows: [{name: 'a', tok: 5000, cost: 0, unp: 5000}, {name: 'b', tok: 4000, cost: 2, unp: 0}],
  daily: [day('2026-10-13', 5000, 0, 5000), day('2026-10-14', 3000, 0, 0), day('2026-10-15', 1000, 2, 0)]};
R.h = tkRange();
WKR = Object.assign({}, WKR, {unp: 0}); R.h0 = tkRange();
delete WKR.unp; R.old = tkRange();
R.all = tkCost({cost: 0, tok: 5, unp: 5}); R.free = tkCost({cost: 0, tok: 5, unp: 0}); R.none = tkCost({cost: 0, tok: 0, unp: 0});
R.part = tkCost({cost: 2, tok: 9, unp: 5});
""")
        trs = [x for x in R["h"].split("<tr") if "<s>" in x]
        self.assertIn("<td class=brv>$2.0</td>", trs[0].replace(' title="Cost excludes the live share since the last count"', ""))
        self.assertIn("<td class=brv>$0</td>", trs[1])
        self.assertIn("<td class=brv>—</td>", trs[2])
        self.assertIn("+5K tokens without a price", R["h"])
        for k in ("h0", "old"):
            self.assertNotIn("without a price", R[k])
        self.assertEqual((R["all"], R["free"], R["none"], R["part"]), ("—", "$0", "$0", "$2.0"))

    def test_models_platform_and_agent_total(self):
        stubs = STUBS.replace(", tkModels = () => ''", "") + r"""
const T0 = Date.UTC(2026, 7, 3, 12) / 1000, EXTU = {cx: {tok: 1, cost: 1}}, SESS = [];
const aiLogo = () => '', platName = p => p, extRateDetail = () => '', extCostTip = () => '', extCostStr = () => '', agoAt = () => '', stamp = () => '';
"""
        R = run(r"""
WKR = {models: [{name: 'x', tok: 50, cost: 0, unp: 50}, {name: 'y', tok: 9, cost: 0, unp: 0}]};
R.mo = tkModels();
R.pl = tkPlat({today: 'd', daily: [{d: 'd', tok: 50, cost: 0, unp: 50}]});
const agc = {at: 1, ms: 1, sub: 1, subtok: 1, all: 1, n: 1, types: 1, rows: [{type: 'e', n: 1, tok: 1, cost: 1, avg: 1, last: 0}]};
R.ag = tkAgentCost({agc: Object.assign({since: T0}, agc)});
R.ag0 = tkAgentCost({agc: Object.assign({since: null}, agc)});
""", FNS + ("TV", "tkModels", "tkPlat", "tkAgentCost"), stubs)
        self.assertEqual((R["mo"].count("<td class=brv>—</td>"), R["mo"].count("<td class=brv>$0</td>")), (1, 1))
        self.assertIn("<td class=brv>—</td>", R["pl"])
        self.assertIn("Total since 8/3/2026 · biggest cost first", R["ag"])
        self.assertIn("<i>Total · biggest cost first", R["ag0"])
        for k in ("ag", "ag0"):
            self.assertNotIn("All-time", R[k])

    def test_limit_share_uses_primary_tokens(self):
        with open(os.path.join(ROOT, "web", "js", "46-tokens-tab.js"), encoding="utf-8") as f:
            s = f.read()
        self.assertIn("(lim && r.pctx > 0 ? fmtPct(pct(r.pctx)) : '—')", s)   # missing pctx (demo, old body) -> dash, not NaN
        self.assertIn("(lim && b.pctx > 0 ? ", s)

    def test_redraws_with_range(self):
        self.assertNotEqual(self.R["h"], self.R["h3"])
        self.assertIn("10/12", self.R["h3"])
        self.assertNotIn("10/12", self.R["h"])
