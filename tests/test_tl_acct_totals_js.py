"""Timeline header and token strip follow the account pick (74b tlFold / tlHeadHtml, 74 tlTokRow) and name undrawn rows."""
import json
import os
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_saver_quota_js import i18n, jconst

FNS = ("tlFold", "tlHeadHtml", "tlTokRow")
SCEN = r"""
let tlErr = '';
const acctLabel = x => x.plat ? '' : x.acct || 'me';
const fmtTok = n => n + 'T', thc = (a, b) => b, platName = p => p, aiLogo = () => '', tlHh = t => String(t);
const FOLD = (n, peak, cut, v) => ({n, peak, cut, v, sum: v.reduce((a, b) => a + b, 0)});
const D = {hours: 48, n: 12, peak: 8, cut: 5, tok: {t0: 0, step: 60, v: [30, 70], sum: 100}, ext: {n: 1, peak: 1, cut: 0},
  accts: {'': FOLD(9, 6, 5, [30, 0]), work: FOLD(4, 3, 0, [0, 70])}, rows: [{kind: 'sess'}, {kind: 'a', acct: 'work'}]};
const tip = (d, pk) => { const f = tlFold(d, pk), h = tlHeadHtml(f, [], 0, ''); return h.match(/<span class=tlsum title="([^"]*)"/)[1]; };
const cells = pk => (tlTokRow(tlFold(D, pk), v => v / 1.2, '').match(/class=tlkb/g) || []).length;
R.all = tip(D, ''); R.me = tip(D, 'me'); R.work = tip(D, 'work'); R.none = tip(D, 'third');
R.cells = [cells(''), cells('me'), cells('work'), cells('third')];
R.shown = /· 5 rows not drawn<\/em>/.test(tlHeadHtml(tlFold(D, 'me'), [], 0, ''));
R.notShown = /not drawn/.test(tlHeadHtml(tlFold(D, 'work'), [], 0, ''));
const P = Object.assign({}, D, {accts: undefined, rows: [{kind: 'sess'}, {kind: 'a'}]});   // primary rows only
R.prim = tlFold(P, 'me') === P; R.primOther = tip(P, 'work');
const O = Object.assign({}, P, {rows: D.rows});                                        // no per-account totals sent
R.unknown = tlFold(O, 'work') === O;
LANG = 'ko'; R.ko = tip(D, '');
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlAcctTotals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = "var document = {getElementById: () => null};\n" + i18n() + "\n" + jconst("esc") + "\n" + "\n".join(js_fn(f) for f in FNS) + "\nconst R = {};\nLANG = 'en';\n" + SCEN \
            + "\nprocess.stdout.write(JSON.stringify(R));"
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_pick_changes_tokens_peak_count_and_cut(self):
        self.assertEqual(self.R["all"], "Last 48h · 12 subagents · peak 8 at once · 5 rows not drawn · tokens 100T")
        self.assertEqual(self.R["me"], "Last 48h · 9 subagents · peak 6 at once · 5 rows not drawn · tokens 30T")
        self.assertEqual(self.R["work"], "Last 48h · 4 subagents · peak 3 at once · tokens 70T")
        self.assertEqual(self.R["cells"], [2, 1, 1, 0])

    def test_account_without_rows_keeps_only_the_external_ones(self):
        self.assertEqual(self.R["none"], "Last 48h · 1 subagents · peak 1 at once · tokens 0T")
        self.assertEqual(self.R["primOther"], self.R["none"])

    def test_payload_without_folds(self):
        self.assertTrue(self.R["prim"])
        self.assertTrue(self.R["unknown"])       # totals stay as sent, never a false 0

    def test_cut_note(self):
        self.assertTrue(self.R["shown"])
        self.assertFalse(self.R["notShown"])
        self.assertIn("행 5개는 그리지 않음", self.R["ko"])


if __name__ == "__main__":
    unittest.main()
