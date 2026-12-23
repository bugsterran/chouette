"""Timeline «Window summary» card (web/js/76 tlSumDraw): Results + Evidence by default, «More» adds
Waited on you · Outliers · Cost (remembered in localStorage), and a throwing storage still renders."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


FNS = ("TV", "tlSumDur", "tlExtTok", "tlSumMoreOn", "tlSumMoreSet", "tlSumWork", "tlSumDraw", "visitVerdict")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlWindowSummary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = "\n".join(js_fn(n) for n in FNS) + r"""
const visitDefs = () => ['s1', 's2'];
const rangeLbl = h => h + 'h', softErr = () => {};
const T = s => s, U = (n, u) => n + u, fmtTok = n => 'K' + n, aiLogo = p => '[' + p + ']';
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const TLSUM_MORE_KEY = 'chouette.tlsumMore';
const document = { getElementById: () => null };
let STORE = {}, THROW = false;
const lsGet = (k, d) => { if(THROW) throw new Error('blocked'); return k in STORE ? STORE[k] : d; };
const lsSet = (k, v) => { if(THROW) throw new Error('blocked'); STORE[k] = v; };
const curWinTok = () => 5000, BURN = { cur: { start: 0 } };
let tlSumHtml = '';
const SESS = [{ cwd: '/w/a', repos: ['/r/a'], plrun: [
  { name: 'p', cur: 's2', t0: 1100, end: 1500, stages: { s1: { o: 'done', from: { s2: 2 } }, s2: { o: 'done', from: {} } },
    past: [{ t0: 1050, end: 1080, stages: { s1: { o: 'fail', from: {} } } }, { t0: 10, end: 20, stages: {} }] },
  { t0: 1700, end: 0, stages: { s1: { o: 'run', from: {} } } }] }];
const tlLiveOf = (cwd) => SESS.find(x => x.cwd === cwd);
const PLEV = { '/r/a': {
  rows: [{ ts: 1200, rc: 0, steps: [] }, { ts: 1300, rc: 1, steps: [{ name: 'gates', rc: 0 }, { name: 'tests', rc: 2 }] },
         { ts: 1250, rc: 1, steps: [{ name: 'older', rc: 1 }] }, { ts: 10, rc: 1, steps: [] }],
  cms: [{ h: 'aaaaaaa1', ct: 1100 }, { h: 'aaaaaaa1', ct: 1100 }, { h: 'bbbbbbb2', ct: 1900 }, { h: 'ccccccc3', ct: 5 }] } };
const plEvRows = p => (PLEV[p] || {}).rows || [], plEvCommits = p => (PLEV[p] || {}).cms || [];
const ag = (s, e, x) => Object.assign({ kind: 'agent', start: s, end: e, tc: 3, fin: 1, type: 'worker<x>' }, x || {});
const TLD = { ok: true, at: 2000, hours: 1, tok: { t0: 1000, sum: 8000 }, rows: [
  { kind: 'sess', cwd: '/w/a', wt: [2, 120] }, { kind: 'sess', cwd: '/w/b', plat: 'cx', tk: 40 },
  ag(1000, 1060), ag(1000, 1060), ag(1000, 1060), ag(1000, 1900)] };
const draw = () => { const host = { innerHTML: '', firstChild: null }; tlSumHtml = ''; tlSumDraw(host); return host.innerHTML; };
const out = { def: draw() };
STORE['chouette.tlsumMore'] = '1'; out.more = draw();
const E = PLEV['/r/a'], cms0 = E.cms, rows0 = E.rows;
const cmN = t => Array.from({ length: 30 }, (_, i) => ({ h: 'c' + (1000000 + i), ct: t + i }));
const evN = t => Array.from({ length: 60 }, (_, i) => ({ ts: t + i, rc: 0, steps: [] }));
E.cms = cmN(1100); E.rows = evN(1100); out.capped = draw();
E.cms = cmN(990); E.rows = evN(990); out.reach = draw();     // full lists that reach back before the window
E.cms = cms0; E.rows = rows0; TLD.ns = 9; out.part = draw(); delete TLD.ns;
const rs = TLD.rows, repos = n => Array.from({ length: n }, (_, i) => ({ kind: 'sess', cwd: i ? '/w/x' + i : '/w/a' }));
TLD.rows = repos(6); out.six = draw(); TLD.rows = repos(7); out.seven = draw();
TLD.rows = repos(7).map((r, i) => Object.assign(r, { start: 100 + i, end: i ? 1200 + i : 1990 })).sort((a, b) => (a.cwd === '/w/a') - (b.cwd === '/w/a'));
const ord0 = TLD.rows.map(r => r.cwd).join(); out.recent = draw(); out.kept = ord0 === TLD.rows.map(r => r.cwd).join(); TLD.rows = repos(7);
E.rows = []; out.none7 = draw(); TLD.rows = repos(6); out.none6 = draw(); E.rows = rows0; TLD.rows = rs;
THROW = true; out.thr = draw();
let setOk = true; try { tlSumMoreSet(true); } catch(e) { setOk = false; }
out.setOk = setOk;
process.stdout.write(JSON.stringify(out));
"""
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_default_rows(self):
        h = self.R["def"]
        self.assertIn("<i>Results</i>", h)
        self.assertIn("<i>Evidence</i>", h)
        for k in ("Waited on you", "Outliers", "Cost"):
            self.assertNotIn("<i>" + k + "</i>", h)
        self.assertIn("More ▾", h)

    def test_results_and_evidence_values(self):
        h = self.R["def"]
        self.assertIn("2 commits", h)                     # dedup by hash, out-of-window dropped
        self.assertIn("3 pipeline runs", h)               # two current + one past in window
        self.assertIn("✓1 ✕1 ↺2", h)
        self.assertIn("3 gate runs · PASS 1 · FAIL 2", h)
        self.assertIn("last failure tests", h)            # first rc≠0 step of the newest FAIL row

    def test_more_adds_rows(self):
        h = self.R["more"]
        for k in ("Results", "Evidence", "Waited on you", "Outliers", "Cost"):
            self.assertIn("<i>" + k + "</i>", h)
        self.assertIn("2 prompts · 2m", h)
        self.assertIn("worker&lt;x>", h)
        self.assertIn("per commit K4020", h)              # (8000 + 40) / 2: tokens of the whole range, not the 5h window (5000)
        self.assertIn("Less ▴", h)

    def test_capped_lists_are_lower_bounds(self):
        h = self.R["capped"]
        self.assertIn("≥30 commits", h)
        self.assertIn("≥60 gate runs", h)
        self.assertIn("per commit ≤K268", h)              # 8040 / 30
        h = self.R["reach"]
        self.assertIn("<b>20 commits", h)                 # 990..1019, the window starts at 1000
        self.assertIn("<b>50 gate runs", h)
        self.assertIn("per commit K402", h)
        self.assertIn("≥2 commits", self.R["part"])       # session rows left out: their repos may be missing
        self.assertIn("<b>2 commits", self.R["six"])
        self.assertIn("≥2 commits", self.R["seven"])      # only six repos are read
        self.assertIn("≥0 gate runs", self.R["none7"])
        self.assertIn("no gate runs", self.R["none6"])

    def test_most_recently_active_repos_are_read_first(self):
        h = self.R["recent"]                              # the busiest repo is the 7th row, but the last one active
        self.assertIn("≥2 commits", h)
        self.assertIn("≥3 gate runs", h)
        self.assertTrue(self.R["kept"])                   # the payload's own row order is left alone

    def test_caps_match_the_server(self):
        n = re.search(r"^EV_CM_N = (\d+)", _src("chouette", "harness_evidence.py"), re.M).group(1)
        e = re.search(r'"evidence": harness_evidence\.recent\(proj, (\d+)\)', _src("chouette", "harness_plat.py")).group(1)
        self.assertIn("const TLSUM_CM = %s, TLSUM_EV = %s;" % (n, e), _src("web", "js", "76-timeline-drawer.js"))

    def test_throwing_storage_still_renders(self):
        h = self.R["thr"]
        self.assertIn("<i>Results</i>", h)
        self.assertNotIn("<i>Cost</i>", h)
        self.assertTrue(self.R["setOk"])

    def test_removed_rows(self):
        for h in (self.R["def"], self.R["more"]):
            self.assertNotIn("Longest gap", h)
            self.assertNotIn("Running now", h)
            self.assertNotIn("<i>Total</i>", h)


if __name__ == "__main__":
    unittest.main()
