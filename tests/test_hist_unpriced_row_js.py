"""History rows (85 paintHist): only a cell with «+N tokens without a price» is boxed with its button (60-sessions.css .hsrp)."""
import os
import re
import shutil
import unittest

from tests._load import ROOT
from tests.test_hist_acct_pick_js import run

SCEN = r"""
const row = o => Object.assign({date: '2026-10-02', plat: 'cc', project: 'a', cwd: '/w/a', from: 1, to: 2, tok: 10}, o);
HIST = {ok: true, days: 7, list: [{date: '2026-10-02', n: 3, tok: 30, cost: 1, rows: [
  row({sid: 'priced-row', cost: 1}), row({sid: 'partly-row', cost: 1, unp: 5}), row({sid: 'unpriced-row', cost: 0, unp: 5})]}]};
paintHist(); R.h = BOX.innerHTML;
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class HistUnpriced(unittest.TestCase):
    def test_only_the_named_amount_is_boxed(self):
        h = run(SCEN)["h"]
        rows = {s: h[h.index('data-sid="%s"' % s):].split("<div class=hub", 1)[0] for s in ("priced-row", "partly-row", "unpriced-row")}
        self.assertRegex(rows["partly-row"], r"<span class=hsrp><button .*</button><em>T10 · \$1 · \+T5 tokens without a price</em></span></div>$")
        for s in ("priced-row", "unpriced-row"):
            self.assertNotIn("hsrp", rows[s])
            self.assertRegex(rows[s], r"</button><em>.*</em></div>$")

    def test_box_has_no_pull_back(self):
        with open(os.path.join(ROOT, "web", "css", "60-sessions.css"), encoding="utf-8") as f:
            css = f.read()
        box = re.search(r"^\.hsrp\{[^}]*\}", css, re.M).group(0)
        self.assertIn("margin-left:auto", box)
        self.assertNotIn("-", box.replace("margin-left", "").replace("inline-flex", "").replace("align-items", ""))
        self.assertNotIn(".hsrp > .hsrz + em", css)


if __name__ == "__main__":
    unittest.main()
