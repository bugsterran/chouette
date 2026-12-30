"""Structure «Size» (80 paintStruct): no snapshot with code -> the «no structure» message with the selects, never a blank canvas;
one empty early snapshot still draws. The time slider has an accessible name."""
import json
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import js_fn
from tests._node import node_e

PRE = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const mainView = 'struct', SESS = [], strOn = ['/w/a'], strLoad = {}, STR_COL = [], box = { innerHTML: '', querySelector: () => null };
let strSessSig = '', strBrH = '', strMs = 0, strMode = 'size', strAxis = 'recent', strTests = 0, strErr = '', strZoom = '', strFull = 0, strPlay = 0, strIdx = 0, STR = null, WIRED = 0;
const document = { getElementById: id => id === 'feed' ? box : null };
function strPickDef(){} function strSessKey(){ return ''; } function strProjList(){ return []; } function ppComboHtml(){ return ''; } function strPickProj(){}
function strBrHtml(){ return ''; } function tbSlot(){} function strWire(){ WIRED++; } function strSyncBar(){} function strPanel(){ return ''; } function strColor(){ return ''; }
const paint = snaps => { STR = { ok: true, snaps }; strIdx = snaps.length - 1; box.innerHTML = ''; paintStruct(); return box.innerHTML; };
const FULL = { areas: [{ key: 'x', name: 'x', lines: 5, n: 1, fns: [] }], total: 5 }, NONE = { areas: [], total: 0, excluded: { test: 3, testLines: 40 } };
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class StructSizeEmpty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = (PRE + i18n_prelude("'ko'") + "\n".join(js_fn(n) for n in ("strHdBadge", "strExLine", "paintStruct"))
               + "\nprocess.stdout.write(JSON.stringify({none: paint([NONE, NONE]), early: paint([NONE, FULL]), zero: paint([]), wired: WIRED}));")
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_no_code_shows_message_and_keeps_selects(self):
        h = self.R["none"]
        self.assertIn("class=strload", h)
        self.assertNotIn("<canvas", h)
        self.assertNotIn("strtt", h)                     # no «0 lines» total
        for s in ("id=strax", "id=strtf", "id=strmd", "class=strex"):
            self.assertIn(s, h)
        self.assertIn("40", h.split("class=strex")[1])   # why it is empty: the excluded tests of the last snapshot

    def test_no_snapshots_same_message(self):
        self.assertIn("class=strload", self.R["zero"])
        self.assertNotIn("class=strex", self.R["zero"])

    def test_one_empty_early_snapshot_still_draws(self):
        self.assertIn("<canvas id=strcv>", self.R["early"])
        self.assertNotIn("class=strload", self.R["early"])
        self.assertEqual(self.R["wired"], 3)

    def test_slider_has_name(self):
        self.assertRegex(self.R["early"], r'<input type=range class=strrg id=strrg aria-label="스냅샷"')


if __name__ == "__main__":
    unittest.main()
