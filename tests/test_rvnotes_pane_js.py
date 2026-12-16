"""Review line comments (web/js/88e-rvnotes.js) in the Overview «Changes» pane (#ovcpb): gutter only with a path and a pane
session, drafts under sidereus.rvnotes.<sid>, the 88c drawer recounts after a save; the diff popup (&rvsid) is unchanged."""
import json
import os
import subprocess
import unittest

from tests._load import ROOT
from tests._node import node_e

SRC = os.path.join(ROOT, "web", "js", "88e-rvnotes.js")

# Minimal DOM/global stubs; one fake box per id records which body the module used.
STUBS = r"""
const LS = {}, CALLS = {rvPaint: 0, ids: []};
const localStorage = {getItem: k => (k in LS ? LS[k] : null), setItem: (k, v) => { LS[k] = String(v); },
                      removeItem: k => { delete LS[k]; }};
const T = s => s, esc = s => String(s), softErr = () => {}, note = () => {};
let diffRepo = '/popup-repo';
const RV = {sid: ''};
function rvPaint(){ CALLS.rvPaint++; }
function mkBox(id){
  const ta = {value: '', focus: () => {}}, bar = {textContent: ''};
  return {id, ta, bar, firstElementChild: bar, inside: new Set(),
    querySelector: s => (s.indexOf('textarea') >= 0 ? ta : null),
    querySelectorAll: () => [], insertAdjacentHTML: () => {}, contains: el => el === ta || (el && el.inBox === id)};
}
const BOXES = {dbody: mkBox('dbody'), ovcpb: mkBox('ovcpb')}, H = {};
const document = {getElementById: id => { CALLS.ids.push(id); return BOXES[id] || null; },
                  querySelector: () => null, addEventListener: (k, f) => { H[k] = f; }};
const window = {addEventListener: (k, f) => { H['w' + k] = f; }};
"""


def run(qs, body):
    pre = "const ISPOP = " + ("true" if qs else "false") + ", WPQ = new URLSearchParams(" + json.dumps(qs) + ");\n"
    with open(SRC, encoding="utf-8") as f:
        src = f.read()
    code = pre + STUBS + src + "\nconst OUT = {};\n" + body + "\nconsole.log(JSON.stringify(OUT));"
    return json.loads(subprocess.run(node_e(code), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


# Fake gutter click: the button sits inside `box`, in a table for path a.py.
CLICK = r"""
function clickGutter(box, ln){
  const tb = {dataset: {rvp: 'a.py'}, querySelector: () => null}, tr = {querySelector: () => ({textContent: 'x = ' + ln})};
  const b = {inBox: box, dataset: {rn: String(ln)}, classList: {contains: c => c === 'rvnb'},
             closest: s => (s === 'tr' ? tr : (s === 'table[data-rvp]' ? tb : (s === '.rvnb, [data-rvn]' ? b : null)))};
  H.click({target: {closest: s => b.closest(s)}, shiftKey: false});
}
"""


class RvnPane(unittest.TestCase):
    def test_gutter_needs_path_and_pane_sid(self):
        r = run("", """
OUT.none = rvnGut('a.py', 3) + rvnAttr('a.py');
rvnPaneSet('bad id!', '/r'); OUT.bad = rvnGut('a.py', 3);
rvnPaneSet('sess-abc123', '/r');
OUT.noPath = rvnGut('', 3) + rvnAttr('');
OUT.on = rvnGut('a.py', 3); OUT.attr = rvnAttr('a.py');
""")
        self.assertEqual((r["none"], r["bad"], r["noPath"]), ("", "", ""))
        self.assertIn('data-rn="3"', r["on"])
        self.assertEqual(r["attr"], ' data-rvp="a.py"')

    def test_pane_save_stores_by_sid_and_recounts_drawer(self):
        r = run("", CLICK + """
rvnPaneSet('sess-abc123', '/r');
clickGutter('ovcpb', 7);
OUT.editing = rvnEditing(); OUT.edRepo = RVN_ED.repo;
BOXES.ovcpb.ta.value = '  fix this  ';
H.input({target: {matches: s => s === '.rvnta', inBox: 'ovcpb', value: '  fix this  '}});
CALLS.ids = [];
rvnSaveEd();
OUT.after = rvnEditing(); OUT.ids = CALLS.ids; OUT.rvPaint = CALLS.rvPaint; OUT.keys = Object.keys(LS);
OUT.n = JSON.parse(LS['sidereus.rvnotes.sess-abc123'])[0];
""")
        self.assertTrue(r["editing"])
        self.assertEqual(r["edRepo"], "/r")
        self.assertFalse(r["after"])
        self.assertEqual(r["keys"], ["sidereus.rvnotes.sess-abc123"])
        self.assertEqual((r["n"]["p"], r["n"]["ln"], r["n"]["repo"], r["n"]["c"]), ("a.py", 7, "/r", "fix this"))
        self.assertEqual(r["rvPaint"], 1)
        self.assertNotIn("dbody", r["ids"])

    def test_pane_switch_drops_editor(self):
        r = run("", CLICK + """
rvnPaneSet('sess-abc123', '/r'); clickGutter('ovcpb', 2); OUT.a = rvnEditing();
rvnPaneSet('sess-abc123', '/r'); OUT.same = rvnEditing();
rvnPaneSet('sess-zzz999', '/r'); OUT.b = rvnEditing();
""")
        self.assertEqual((r["a"], r["same"], r["b"]), (True, True, False))

    def test_click_outside_pane_ignored(self):
        r = run("", CLICK + "rvnPaneSet('sess-abc123', '/r'); clickGutter('elsewhere', 2); OUT.e = rvnEditing();")
        self.assertFalse(r["e"])

    def test_popup_path_unchanged(self):
        r = run("?rvsid=popsid1", CLICK + """
rvnPaneSet('sess-abc123', '/r');
OUT.sid = rvnSid();
clickGutter('dbody', 4); OUT.edRepo = RVN_ED.repo;
BOXES.dbody.ta.value = 'why';
CALLS.ids = [];
rvnSaveEd();
OUT.ids = CALLS.ids; OUT.rvPaint = CALLS.rvPaint; OUT.keys = Object.keys(LS);
""")
        self.assertEqual(r["sid"], "popsid1")
        self.assertEqual(r["edRepo"], "/popup-repo")
        self.assertEqual(r["keys"], ["sidereus.rvnotes.popsid1"])
        self.assertEqual(r["rvPaint"], 0)
        self.assertNotIn("ovcpb", r["ids"])


if __name__ == "__main__":
    unittest.main()
