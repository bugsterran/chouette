"""Tools list after a failed read (web/js/47-tools.js): the error row has «Retry», a click reads again inside the 60 s gate, a paint does not."""
import json
import os
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_switch
from tests._load import ROOT
from tests._node import node_e

_ENV = """
let LANG = 'en', NOW = 1e12, FAIL = true;
const GETS = [], L = {}, HOLD = [];
Date.now = () => NOW;
globalThis.setTimeout = () => 0;
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const document = {activeElement: null, querySelectorAll: () => [], addEventListener(t, f){ (L[t] = L[t] || []).push(f); }};
const box = {innerHTML: '', querySelector: () => null};
const mainView = 'tools', TLVIEW = 'tools', fetchErrMsg = () => '<down>';
function kbHold(...s){ HOLD.push(s); }
function tlPaint(){ paintTools(box); }
async function getJSON(u){ GETS.push(u); if(FAIL) throw new TypeError('x'); return {ok: true, items: []}; }
const click = sel => L.click.forEach(f => f({target: {closest: s => s === sel ? {dataset: {}} : null}}));
const tick = async () => { for(let i = 0; i < 9; i++) await null; };
"""


def _js(body):
    with open(os.path.join(ROOT, "web", "js", "47-tools.js"), encoding="utf-8") as f:
        src = f.read()
    r = subprocess.run(node_e(i18n_switch() + _ENV + src + "\n(async () => { const R = await (async () => { " + body
                              + " })(); console.log(JSON.stringify(R)); })();"),
                       capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ToolsRetry(unittest.TestCase):
    def test_failed_read_draws_retry_and_escapes_the_reason(self):
        h = _js("tlPaint(); await tick(); return box.innerHTML;")
        self.assertIn("data-tvwretry>Retry</button>", h)
        self.assertIn("&lt;down&gt;", h)

    def test_click_reads_again_inside_the_gate_and_paints_do_not(self):
        r = _js("tlPaint(); await tick(); NOW += 5000; tlPaint(); tlPaint(); await tick(); const a = GETS.length;"
                " FAIL = false; click('[data-tvwretry]'); const load = box.innerHTML; await tick();"
                " return {a, b: GETS.length, load, end: box.innerHTML, hold: HOLD};")
        self.assertEqual((r["a"], r["b"]), (1, 2))      # repaints of the error row never refetch
        self.assertIn("Loading…", r["load"])
        self.assertNotIn("data-tvwretry", r["end"])
        self.assertIn("No tools found", r["end"])
        self.assertEqual(r["hold"], [[".tvw [data-tvwretry]", ".tvwr[data-tid]"]])

    def test_second_failure_shows_retry_again(self):
        h = _js("tlPaint(); await tick(); click('[data-tvwretry]'); await tick(); return [GETS.length, box.innerHTML];")
        self.assertEqual(h[0], 2)
        self.assertIn("data-tvwretry", h[1])


if __name__ == "__main__":
    unittest.main()
