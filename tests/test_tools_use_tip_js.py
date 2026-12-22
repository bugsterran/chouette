"""Tools list «Uses (30d)» titles (web/js/47-tools.js): what the number counts — calls made, and by name over every project on a project row."""
import json
import unittest

from tests.test_tools_ext_js import _row, _rows, _uses_cell
from tests.test_tools_load_js import _TL, _run


class ToolsUseTipJs(unittest.TestCase):
    def test_B12_project_row_says_all_projects(self):
        _, hs = _rows([_row(scope="project", proj="/w/a"), _row(scope="project", proj="/w/a", uses=0, last=0), _row(),
                       _row(kind="hook", scope="project", proj="/w/a", uses=0, last=0), _row(scope="project", plat="cx", uses=None)])
        tip = "Uses of this name in all projects"
        self.assertEqual(_uses_cell(hs[0]), '<td class=brv title="5 · %s">3</td>' % tip)
        self.assertEqual(_uses_cell(hs[1]), '<td class=brv title="%s">—</td>' % tip)
        self.assertEqual(_uses_cell(hs[2]), '<td class=brv title="5">3</td>')
        self.assertEqual(_uses_cell(hs[3]), '<td class=brv title="Run counts of hooks are in Harness"></td>')   # K9: unknown, never «—»
        self.assertNotIn(tip, _uses_cell(hs[4]))                          # another CLI: not counted, says so

    def test_B13_uses_header_says_calls_made(self):
        th = '<th title="Calls made, including denied or failed ones">Uses (30d)</th>'
        out = _run(["tvwPlugins"], "console.log(JSON.stringify(tvwPlugins([{name: 'p', on: true, n: 1, load: 1, uses: 1}], 1)));")
        self.assertIn(th, out)
        with open(_TL, encoding="utf-8") as f:
            src = f.read()
        pre = ("function lsGet(k, d){ return d; } const stamp = s => s; var mainView = 'tools', TLVIEW = 'tools';"
               " const document = {addEventListener(){}}; Date.now = () => 1;\n")
        items = [_row(id=k + ":1", kind=k, load=1, loadPart=1) for k in ("skill", "agent", "cmd", "mcp", "hook")]
        h = _run([], src + "\nTOOLS = {ok: true, items: %s}; toolsAt = 1; const box = {innerHTML: '', querySelector(){ return null; }};"
                 " paintTools(box); console.log(JSON.stringify(box.innerHTML));" % json.dumps(items), pre)
        self.assertEqual([th in t for t in h.split("<table")[1:]], [True] * 4 + [False])   # a hook row has no use count to explain
        self.assertEqual(h.count("Uses (30d)</th>"), 5)


if __name__ == "__main__":
    unittest.main()
