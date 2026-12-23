"""Every reader of the Timeline window totals says what the header says: «Window summary» › More (76 tlSumDraw) and the
time cursor (75 tlTokAt), with rows cut and with an account picked. The cursor never folds on a mouse move."""
import json
import os
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_saver_quota_js import i18n, jconst

FNS = ("tlFold", "tlHeadHtml", "tlTokAt", "tlSumDraw", "tlSumWork", "tlSumDur", "tlExtTok", "curWinTok", "visitVerdict", "acctInPick")
SCEN = r"""
let tlErr = '', PICK = '', tlSumHtml = '', tlCurD = null, FOLDS = 0;
const acctLabel = x => x.plat ? '' : x.acct || 'me', acctPick = () => PICK;
const fmtTok = n => n + 'T', thc = (a, b) => b, platName = p => p, aiLogo = () => '';
const tlSumMoreOn = () => true, tlLiveOf = () => null, plEvRows = () => [], plEvCommits = () => [], visitDefs = () => [];
const run = t0 => ({name: 'p', t0, end: 0, stages: {}});
SESS = [{cwd: '/a', plrun: [run(50)]}, {cwd: '/b', acct: 'work', plrun: [run(60), run(70)]}];
const F = (n, ns, peak, cut, wt, v) => ({n, ns, peak, cut, wt, v, sum: v.reduce((a, b) => a + b, 0)});
const S = x => Object.assign({kind: 'sess', cwd: '/a', start: 0, end: 120, tk: 0}, x), A = x => Object.assign({start: 0, end: 60, tc: 4, fin: 1}, x);
TLD = {ok: true, at: 120, hours: 48, n: 12, ns: 7, wt: [5, 300], peak: 8, cut: 6, tok: {t0: 0, step: 60, v: [30, 70], sum: 100},
  accts: {'': F(9, 5, 6, 6, [4, 240], [30, 0]), work: F(4, 3, 3, 0, [1, 60], [0, 70])}, ext: {n: 1, ns: 1, peak: 1, cut: 0, wt: [0, 0]},
  rows: [S(), S({cwd: '/b', acct: 'work'}), A(), A({acct: 'work'}), A({acct: 'work'})]};
const fold0 = tlFold; tlFold = (d, p) => { FOLDS++; return fold0(d, p); };
const see = (p, burn) => { PICK = p; BURN = burn == null ? null : {ok: true, cur: {start: burn}}; tlCurD = tlFold(TLD, p);   // as paintTl does
  const host = {innerHTML: '', firstChild: null}; tlSumHtml = ''; tlSumDraw(host);
  const n0 = FOLDS, at = [60, 90, 120].map(t => tlTokAt(t));
  return {head: tlHeadHtml(tlCurD, [], 0, '').match(/title="([^"]*)"/)[1], sum: host.innerHTML.replace(/<[^>]+>/g, ' ').replace(/ +/g, ' '),
          cum: at.map(x => x && x.cum), whole: at[0] && at[0].sum, folds: FOLDS - n0}; };
R.all = see('', null); R.me = see('me', null); R.work = see('work', null); R.none = see('third', null);
R.w5 = see('', 60).sum; R.w5work = see('work', 60).sum; R.w5me = see('me', 60).sum;
tlCurD = null; R.noPaint = tlTokAt(60);
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlTotalsReaders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = "var document = {getElementById: () => null};\n" + i18n() + "\n" + jconst("esc") + "\n" + "\n".join(js_fn(f) for f in FNS) \
            + "\nconst R = {};\nLANG = 'en';\n" + SCEN + "\nprocess.stdout.write(JSON.stringify(R));"
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_summary_agrees_with_the_header(self):
        for k, n, ns, tok in (("all", 12, 7, 100), ("me", 9, 5, 30), ("work", 4, 3, 70)):
            self.assertIn("%d subagents" % n, self.R[k]["head"])
            self.assertIn("%d sessions · %d subagents" % (ns, n), self.R[k]["sum"])
            self.assertIn("tokens %dT" % tok, self.R[k]["head"])
            self.assertIn("tokens %dT" % tok, self.R[k]["sum"])

    def test_tool_calls_of_undrawn_rows_are_unknown(self):
        self.assertIn("≥12 tool calls", self.R["all"]["sum"])
        self.assertIn("subagents · 8 tool calls", self.R["work"]["sum"])

    def test_waits_and_runs_follow_the_pick(self):
        for k, wt, runs in (("all", "5 prompts · 5m", 3), ("me", "4 prompts · 4m", 1), ("work", "1 prompt · 1m", 2)):
            self.assertIn(wt, self.R[k]["sum"])
            self.assertIn("%d pipeline runs" % runs, self.R[k]["sum"])

    def test_five_hour_tokens_name_their_account(self):
        self.assertIn("this-window tokens · all accounts 70T", self.R["w5"])
        self.assertIn("this-window tokens · work 70T", self.R["w5work"])
        self.assertIn("this-window tokens · me 0T", self.R["w5me"])

    def test_cursor_reads_the_picked_account_without_folding(self):
        self.assertEqual((self.R["all"]["cum"], self.R["all"]["whole"]), ([30, 65, 100], 100))
        self.assertEqual((self.R["me"]["cum"], self.R["me"]["whole"]), ([30, 30, 30], 30))
        self.assertEqual((self.R["work"]["cum"], self.R["work"]["whole"]), ([0, 35, 70], 70))
        self.assertEqual({self.R[k]["folds"] for k in ("all", "me", "work")}, {0})
        self.assertIsNone(self.R["noPaint"])

    def test_paint_keeps_the_fold_for_the_cursor(self):
        self.assertIn("tlCurD = tlFold(d, tpk)", js_fn("paintTl"))


if __name__ == "__main__":
    unittest.main()
