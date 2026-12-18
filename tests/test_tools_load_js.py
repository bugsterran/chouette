"""Tools list Load column, «Load vs use» sort and «Plugins» block (web/js/47-tools.js tvwLoadCell · tvwSort · tvwSetSort · tvwPlugins).
⚠load null means «not measured», not zero: the cell stays blank with a reason and the group total leaves it out."""
import json
import os
import re
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e

_TL = os.path.join(ROOT, "web", "js", "47-tools.js")
_STUBS = ("const T = s => s; const U = n => String(n); const fmtTok = n => 'k' + n;"
          " const esc = s => String(s).replace(/[&<>\"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;', \"'\": '&#39;'})[c]);\n")


def _run(fns, body, pre=""):
    js = _STUBS + pre + "\n".join(js_fn(n) for n in fns) + "\n" + body
    return json.loads(subprocess.run(node_e(js), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def _sort_init():
    with open(_TL, encoding="utf-8") as f:
        m = re.search(r"^let TOOLSORT = .*;$", f.read(), re.M)
    assert m, "47-tools.js: no top-level let TOOLSORT"
    return m.group(0)


class ToolsLoadJs(unittest.TestCase):
    def test_r3_sort_ratio_null_last_stable(self):
        rows = [{"id": "a", "load": 100, "uses": 9}, {"id": "b", "load": None, "uses": 0}, {"id": "c", "load": 50, "uses": 0},
                {"id": "d", "load": 10, "uses": None}, {"id": "e", "load": 50, "uses": 0}, {"id": "f", "load": None, "uses": 3},
                {"id": "g", "load": 9999, "uses": 0, "on": False}, {"id": "h", "load": 1, "uses": 0}]
        for r in rows:
            r.setdefault("on", True)
        out = _run(["tvwSort"], "const R = %s; console.log(JSON.stringify([tvwSort(R, 'load').map(r => r.id),"
                   " tvwSort(R, 'default').map(r => r.id), R.map(r => r.id)]));" % json.dumps(rows))
        # R3: 50, 50 (tie: server order), 10, 10 (uses null = 0), 1, then unknown Load, then the off row despite its large Load
        self.assertEqual(out[0], ["c", "e", "a", "d", "h", "b", "f", "g"])
        self.assertLess(out[0].index("h"), out[0].index("g"))   # R3: an off row (load 9999) sorts after an on row with load 1
        self.assertEqual(out[1], ["a", "b", "c", "d", "e", "f", "g", "h"])
        self.assertEqual(out[2], ["a", "b", "c", "d", "e", "f", "g", "h"])   # input not mutated

    def test_r3_sort_choice_persists(self):
        pre = ("const LS = new Map(); function lsGet(k, d){ return LS.has(k) ? LS.get(k) : d; } function lsSet(k, v){ LS.set(k, v); }"
               " var PAINTS = 0; function tlPaint(){ PAINTS++; }"
               " const document = {activeElement: null, querySelector(){ return null; }};\n")
        body = (_sort_init() + " const a = TOOLSORT; tvwSetSort('load'); const b = [TOOLSORT, LS.get('chouette.toolsSort'), PAINTS];"
                " const again = eval('(() => { ' + %s + ' return TOOLSORT; })()');"
                " LS.set('chouette.toolsSort', '<x>'); const bad = eval('(() => { ' + %s + ' return TOOLSORT; })()');"
                " console.log(JSON.stringify([a, b, again, bad]));") % (json.dumps(_sort_init()), json.dumps(_sort_init()))
        out = _run(["tvwSetSort"], body, pre)
        self.assertEqual(out, ["default", ["load", "load", 1], "load", "default"])

    def test_r3_select_marks_choice(self):
        out = _run(["tvwSortSel"], "var TOOLSORT = 'load'; console.log(JSON.stringify(tvwSortSel()));")
        self.assertIn('<option value="load" selected>Load vs use</option>', out)
        self.assertIn("data-tvws", out)

    def test_r4_one_line_per_plugin_off_dimmed_escaped(self):
        ps = [{"name": "<b>x", "on": True, "n": 3, "load": 1200, "uses": 7}, {"name": "zz", "on": False, "n": 2, "load": 40, "uses": 0},
              {"name": "q\"", "on": True, "n": 1, "load": None, "uses": None}]
        out = _run(["tvwPlugins"], "console.log(JSON.stringify([tvwPlugins(%s, 1200), tvwPlugins([], 0), tvwPlugins(undefined, 0)]));" % json.dumps(ps))
        h = out[0]
        self.assertEqual(h.count('<tr class="tvwpl'), 3)
        self.assertEqual(h.count('<tr class="tvwpl off">'), 1)
        self.assertIn('<td class=brn title="&lt;b&gt;x">&lt;b&gt;x</td>', h)   # plugin names are escaped in text and title
        self.assertNotIn("<b>x", h)
        self.assertIn('title="q&quot;"', h)
        self.assertIn("≈k1200 tokens", h)   # header total = server loadTotal (off plugins already left out)
        off = h.split('<tr class="tvwpl off">', 1)[1].split("</tr>", 1)[0]
        self.assertIn(">off<", off)
        unk = h.split('title="q&quot;"', 1)[1].split("</tr>", 1)[0]
        self.assertNotIn("k0", unk)   # null load / uses = blank, never 0
        self.assertEqual(out[1:], ["", ""])

    def test_r1_r2_load_cell_titles(self):
        rows = [{"kind": "mcp", "load": None}, {"kind": "agent", "plat": "pi", "load": None}, {"kind": "mcp", "plat": "cx", "load": None},
                {"kind": "hook", "load": None}, {"kind": "skill", "load": 42, "loadB": 170, "bytes": 2048}, {"kind": "hook", "load": 0, "loadB": 0}]
        out = _run(["tvwLoadCell"], "console.log(JSON.stringify(%s.map(tvwLoadCell)));" % json.dumps(rows))
        self.assertEqual(out[0], '<td class=brv title="Not measurable without connecting"></td>')
        self.assertEqual(out[1], '<td class=brv title="Measured for Claude Code only"></td>')
        self.assertEqual(out[2], '<td class=brv title="Measured for Claude Code only"></td>')
        self.assertEqual(out[3], "<td class=brv></td>")   # hook still scanning: unknown, never 0
        self.assertEqual(out[4], '<td class=brv title="Load bytes 170 · File bytes 2048">k42</td>')
        self.assertEqual(out[5], '<td class=brv title="Load bytes 0">k0</td>')   # a measured zero stays 0

    def test_r4_group_load_on_rows_shared_once(self):
        # three rows claiming one hook record: the server splits it into loadPart 30 each (load stays the per-run average)
        rs = [{"on": True, "load": 90, "loadPart": 30}, {"on": True, "load": 90, "loadPart": 30}, {"on": True, "load": 90, "loadPart": 30},
              {"on": False, "load": 500, "loadPart": 500}, {"on": True, "load": 10, "loadPart": 10}]
        out = _run(["tvwGroupLoad"], "console.log(JSON.stringify([tvwGroupLoad(%s), tvwGroupLoad([{on: true, load: null, loadPart: null}]),"
                   " tvwGroupLoad([{on: true, load: 5, loadPart: 5}, {on: true, load: null, loadPart: null}])]));" % json.dumps(rs))
        self.assertEqual(out, [{"tot": 100, "part": False}, None, {"tot": 5, "part": True}])

    def test_r3_r4_paint_sorts_and_repaints_on_choice(self):
        with open(_TL, encoding="utf-8") as f:
            src = f.read()
        items = [{"id": "s1", "kind": "skill", "name": "lo", "scope": "user", "path": "/a", "on": True, "load": 10, "loadPart": 10, "uses": 0},
                 {"id": "s2", "kind": "skill", "name": "hi", "scope": "user", "path": "/b", "on": True, "load": 90, "loadPart": 90, "uses": 0}]
        pre = ("function lsGet(k, d){ return d; } function lsSet(){} const stamp = s => s; var mainView = 'tools', TLVIEW = 'tools';"
               " const document = {addEventListener(){}}; Date.now = () => 1;\n")
        body = ("TOOLS = {ok: true, items: %s, plugins: [{name: 'p1', on: false, n: 1, load: 5, uses: 0}], loadTotal: 100}; toolsAt = 1;"
                " const box = {innerHTML: '', querySelector(){ return {}; }}; paintTools(box); const a = box.innerHTML;"
                " TOOLSORT = 'load'; paintTools(box); console.log(JSON.stringify([a, box.innerHTML]));" % json.dumps(items))
        a, b = json.loads(subprocess.run(node_e(_STUBS + pre + src + "\n" + body), capture_output=True, text=True, check=True,
                                         encoding="utf-8").stdout)
        self.assertLess(a.index('data-tid="s1"'), a.index('data-tid="s2"'))
        self.assertLess(b.index('data-tid="s2"'), b.index('data-tid="s1"'))   # the memo key holds the sort choice
        self.assertIn('<option value="load" selected>', b)
        self.assertLess(a.index("tvwpl off"), a.index("class=tvwg><div"))   # plugin block above the kind groups
        self.assertIn("≈k100 tokens", a.split("class=tvwg><div", 1)[1].split("</div>", 1)[0])   # group total from load, not tok


if __name__ == "__main__":
    unittest.main()
