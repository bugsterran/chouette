"""Settings «Features» pane (web/js/90c-features.js cfgPaneFt + 90d-mailwatch.js mwMount + 90b-mypref.js mpSrvLoad):
unknown server state shows «Loading…» or the error (never an empty list), toggles render once loaded, «Mailbox watch» mounts
only under 'ft', and a finished /api/prefs load repaints the 'ft' pane. One node run with stubbed globals (no live data)."""
import json
import os
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = i18n_prelude("'ko'", ("T",)) + r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const js = f => fs.readFileSync(path.join(ROOT, 'web', 'js', f), 'utf8');
const ins = [], pn = {querySelector: () => null, insertAdjacentHTML: (w, h) => { ins.push(h); }};
const box = {querySelector: s => s === '.cfgpn' ? pn : null, contains: () => false}, m = {hidden: false, contains: () => false};
let dom = false;   // cfgm/cfgbox exist only once the test opens the modal
const c = {T, softErr: () => {}, tabGet: (k, d) => d, tabSet: () => {}, lsGet: (k, d) => d, lsSet: () => true, TE: r => r.err,
  esc: s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'),
  matchMedia: () => ({matches: false, addEventListener: () => {}}), FEATS: {pipeline: false}, LANG: 'ko',
  document: {documentElement: {dataset: {}, style: {setProperty(){}, removeProperty(){}}}, activeElement: null,
    getElementById: id => !dom ? null : id === 'cfgm' ? m : id === 'cfgbox' ? box : null, querySelector: () => null, addEventListener: () => {}},
  GETS: [], NEXT: {ok: false, err: '<boom>'}};
c.getJSON = async u => { c.GETS.push(u); return c.NEXT; };
vm.createContext(c);
vm.runInContext('Date.now = () => 1790000000000', c);
vm.runInContext(['90-settings.js', '90b-mypref.js', '90c-features.js', '90d-mailwatch.js'].map(js).join('\n'), c);
vm.runInContext('PAINTS = []; paintCfg = () => { PAINTS.push(CFGCAT); }', c);
(async () => {
  const R = {};
  R.loading = vm.runInContext('cfgPaneFt()', c);
  await new Promise(r => setTimeout(r, 0));
  R.gets = c.GETS.slice();
  R.err = vm.runInContext('cfgPaneFt()', c);
  vm.runInContext("MPSRV = {ok: true, keys: {}, features: [{id: 'retro', title: 'Insights', set: true, deps: ['hist', 'failures']},"
    + " {id: 'harness', title: 'Harness', set: false, deps: []}], mailbox_watch: {mode: 'on', projects: {}}}", c);
  R.ok = vm.runInContext('cfgPaneFt()', c);
  dom = true;
  vm.runInContext("CFGCAT = 'me'; mwMount()", c); R.mountMe = ins.length;
  vm.runInContext("CFGCAT = 'ft'; mwMount()", c); R.mountFt = ins.slice();
  c.NEXT = {ok: true, keys: {}, features: []};
  vm.runInContext("CFGCAT = 'ft'; mpSrvLoad(true)", c);
  await new Promise(r => setTimeout(r, 0));
  vm.runInContext("CFGCAT = 'disp'; mpSrvLoad(true)", c);
  await new Promise(r => setTimeout(r, 0));
  R.paints = vm.runInContext('PAINTS', c);
  console.log(JSON.stringify(R));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FeaturesPane(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(node_e("const ROOT = %s;\n" % json.dumps(ROOT) + SRC), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.r = json.loads(r.stdout)

    def test_unknown_is_not_empty(self):
        # R1: before /api/prefs answers the pane says so; a failed read shows the error, escaped
        self.assertIn("불러오는 중…", self.r["loading"])
        self.assertEqual(self.r["gets"], ["/api/prefs"])
        self.assertIn("서버 설정을 읽지 못했습니다: &lt;boom&gt;", self.r["err"])
        self.assertNotIn("data-k=mpf", self.r["err"])

    def test_toggles_render(self):
        h = self.r["ok"]
        self.assertIn('data-k=mpf value="retro"', h)
        self.assertIn('data-k=mpf value="harness"', h)
        self.assertNotIn("필요", h)                        # «Needed» never names a core dep that has no row
        self.assertNotIn("class=cfgs", h)                 # the pane title already says «Features»

    def test_mailbox_watch_mounts_under_features(self):
        self.assertEqual(self.r["mountMe"], 0)
        self.assertEqual(len(self.r["mountFt"]), 1)
        self.assertIn("<div class=mwsec>", self.r["mountFt"][0])

    def test_load_repaints_features_pane(self):
        # ⚠without 'ft' in mpSrvLoad's guard the first open stays on «Loading…»
        self.assertEqual(self.r["paints"], ["ft"])


if __name__ == "__main__":
    unittest.main()
