"""Tools list rows of other CLIs (web/js/47-tools.js tvwRow + sidereus/demo_tools.py): CLI logo in the Scope cell only on a
mixed list, a blank Uses cell with a reason for rows whose uses are not counted, demo pi/cx/gm rows read-only and masked.

⚠uses null means «not counted», not zero: printing «—» or 0 read as «never used»."""
import json
import re
import subprocess
import unittest

from tests._load import js_all, js_fn, sidereus
from tests._node import node_e

_STUBS = ("const T = s => s; const U = n => String(n); const fmtTok = n => String(n); const stamp = s => String(s);"
          " function esc(s){ return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/\"/g, '&quot;'); }"
          " const TOOL_SCOPE = {user: 'user', project: 'project', plugin: 'plugin'}; const TOOL_FLAG = {}; var TOOLF = null;"
          " function tvwFlagTip(){ return ''; } function tvwPipes(){ return ''; } function tvwVdRow(){ return ''; }\n")


def _ailg():
    m = re.search(r"^const AILG = \{[\s\S]*?^\};", js_all(), re.M)
    assert m, "web/js: no top-level const AILG"
    return m.group(0) + "\n" + js_fn("aiLogo") + "\n"


def _rows(items):
    """[mp, tvwRow html per item] for a list `items`, rendered as paintTools does."""
    js = (_STUBS + _ailg() + js_fn("tvwMultiPlat") + "\n" + js_fn("tvwLoadCell") + "\n" + js_fn("tvwRow") + "\nconst IT = %s, MP = tvwMultiPlat(IT);"
          " console.log(JSON.stringify([MP, IT.map(r => tvwRow(r, null, MP))]));" % json.dumps(items))
    return json.loads(subprocess.run(node_e(js), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def _row(**kw):
    r = {"id": "skill:1", "kind": "skill", "name": "n", "scope": "user", "proj": "", "path": "/p", "tok": 1,
         "on": True, "ro": False, "uses": 3, "last": 5, "flags": []}
    r.update(kw)
    return r


def _uses_cell(html):
    return re.findall(r"<td class=brv[^>]*>[^<]*</td>", html)[1]   # cells: Load, Uses


class ToolsExtJs(unittest.TestCase):
    def test_logo_only_on_mixed_list(self):
        mp, hs = _rows([_row(), _row(id="agent:2", plat="pi", ro=True, uses=None, last=0)])
        self.assertTrue(mp)
        self.assertIn('<td class=brd><i class="ailg ailg-cc" title="Claude">', hs[0])
        self.assertIn('<td class=brd><i class="ailg ailg-pi" title="Pi">', hs[1])
        self.assertNotIn(">Pi<", hs[1])   # platform name in the title only

    def test_claude_only_list_unchanged(self):
        mp, hs = _rows([_row(), _row(id="cmd:2", kind="cmd")])
        self.assertFalse(mp)
        self.assertNotIn("ailg", "".join(hs))
        self.assertIn("<td class=brd>user</td>", hs[0])

    def test_null_uses_blank_with_reason(self):
        _, hs = _rows([_row(plat="cx", ro=True, uses=None, last=0)])
        self.assertEqual(_uses_cell(hs[0]), '<td class=brv title="Uses are counted for Claude Code only"></td>')

    def test_zero_uses_still_dash(self):
        _, hs = _rows([_row(uses=0, last=0)])
        self.assertEqual(_uses_cell(hs[0]), "<td class=brv>—</td>")

    def test_demo_rows_other_clis(self):
        dt = sidereus("demo_tools")
        code, d = dt._demo_tools(1e9, "/api/tools", "")
        self.assertEqual((code, d["ok"]), (200, True))
        ext = {r["plat"]: r for r in d["items"] if "plat" in r}
        self.assertEqual(sorted(ext), ["cx", "gm", "pi"])
        self.assertEqual([(ext[p]["kind"], ext[p]["name"]) for p in ("pi", "cx", "gm")],
                         [("agent", "scout"), ("mcp", "mailbox"), ("hook", "BeforeTool")])
        for r in ext.values():
            self.assertEqual((r["ro"], r["uses"], r["last"]), (True, None, 0))
            self.assertFalse({"unused", "shadow"} & set(r["flags"]))
        self.assertFalse(ext["gm"]["on"])
        self.assertEqual(d["items"][6]["id"], "mcp:000000000007")   # existing ids stay stable (harness tids pin them)
        code, f = dt._demo_tools(1e9, "/api/tools/file", ext["cx"]["id"])
        self.assertEqual(code, 200)
        self.assertIn("••••", f["text"])

    def test_hn_note_every_platform(self):
        # tvwHn is null for plat != cc; the list must still say why (no project, platform) instead of showing nothing.
        fns = "\n".join(js_fn(n) for n in ("tvwHnOff", "tvwNoProj", "tvwNotCc", "tvwHnNote"))
        cases = [["cc", ""], ["gm", ""], ["cx", "/r"], ["pi", "/r"], ["cc", "/r"], ["gm", "off"]]
        js = (_STUBS + fns + "\nconst out = %s.map(([p, j]) => { globalThis.HN = {plat: p}; globalThis.PLS = {proj: j === 'off' ? '' : j};"
              " globalThis.FEATS = {harness: j !== 'off'}; return tvwHnNote(); }); console.log(JSON.stringify(out));" % json.dumps(cases))
        out = json.loads(subprocess.run(node_e(js), capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        pick, plat = "Pick a project in Pipelines", "follow the Claude Code platform"
        self.assertEqual([(pick in h, plat in h) for h in out],
                         [(True, False), (True, True), (False, True), (False, True), (False, False), (False, False)])


if __name__ == "__main__":
    unittest.main()
