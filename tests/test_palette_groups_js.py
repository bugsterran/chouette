"""Cmd+K palette groups (40d-palette.js): Pipelines · Tools · Projects found by name/metadata only, grouped after Sessions,
capped per group, escaped, and dispatched to the views' own entry points. Node with stubs; no live files."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from tests._load import js_fn
from tests._node import node_e

WEB = Path(__file__).resolve().parent.parent / "web" / "js"
FNS = ("cpKey", "cpRowKey", "cpSessRow", "sessStop", "sessStopLbl", "cpHay", "cpMatch", "cpMatchBy", "cpBase", "cpTabsOff", "cpPipeOn", "cpTplEn",
       "cpPipeRows", "cpToolRows", "cpProjRows", "cpItemRow", "cpGroupsHtml", "cpGoItem")


def consts():
    src = (WEB / "40d-palette.js").read_text(encoding="utf-8")
    return "\n".join(re.search(r"^const " + n + r" = .*$", src, re.M).group(0) for n in ("CP_CAP", "CP_KIND"))


STUB = r"""
const LOG = [];
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = s => s;
const AILG = {cc: ['Claude'], pi: ['pi']};
const aiLogo = p => '<i class=ailg-' + p + '></i>';
const platHay = p => p;
const stateLbl = k => k;
const sessLabel = x => x.state || '';
const softErr = () => {};
let TABS_OFF = '[]';
const lsGet = (k, d) => k === 'mbTabsOff' ? TABS_OFF : d;
var FEATS = {};
const LANG = 'en';
const PLG_TPL_NAMES = {en: {'버그 수정': 'Bug fix'}};
const plgTplShow = t => Object.prototype.hasOwnProperty.call(PLG_TPL_NAMES[LANG], t) ? PLG_TPL_NAMES[LANG][t] : t;
const TOOL_SCOPE = {user: 'user', project: 'project', plugin: 'plugin'};
const PLS = {off: false, projs: {ok: true, projects: [{path: '/w/app', n: 2}, {path: '/w/lib', n: 1}, {path: '/w/none', n: 0}]},
  data: {'/w/app': {ok: true, pipelines: [
      {name: 'bugfix', title: '버그 수정', use: 'zebra-use', rules: 'zebra-rules', stages: [{title: 's', task: 'zebra-task'}]},
      {name: 'release', title: 'Ship it'}]},
    '/w/lib': {ok: true, pipelines: [{name: 'hotfix', title: 'Lib patch'}]}}};
let TOOLS = {ok: true, items: [
  {id: 't1', name: 'review-skill', kind: 'skill', scope: 'user', proj: '', plat: 'cc'},
  {id: 't1', name: 'review-skill', kind: 'skill', scope: 'user', proj: '', plat: 'cc'},
  {id: 't2', name: 'reviewer', kind: 'agent', scope: 'project', proj: '/w/app', plat: 'pi'},
  {id: 't3', name: '<x>', kind: 'mcp', scope: 'plugin', proj: '', plat: 'cc'}]};
let TOOLF = null, mainView = 'time', PROJ = [{p: '/w/app', name: 'app'}, {p: '/w/app', name: 'app'}, {p: '/w/lib', name: 'lib'}];
const strProjList = () => PROJ;
const setMainView = v => { mainView = v; LOG.push('mv:' + v); };
const plOvPick = (p, n) => LOG.push('pick:' + p + ':' + n);
const tlSetView = v => LOG.push('tlv:' + v);
const tvwOpen = id => LOG.push('open:' + id);
const strPickProj = p => LOG.push('str:' + p);
const ROW = {dataset: {tid: 't2'}, scrollIntoView(){ LOG.push('scroll'); }, focus(){ LOG.push('focus'); }};
const document = {querySelectorAll: s => s === '.tvwr[data-tid]' ? [ROW] : []};
const SESS = [{id: 's1', sid: 's1', project: 'app', cwd: '/w/app', state: 'idle'}];
"""


def run(body):
    src = STUB + consts() + "\n" + "\n".join(js_fn(n) for n in FNS) + "\nconst R = {};\n" + body \
        + "\nsetTimeout(() => process.stdout.write(JSON.stringify(R)), 5);"
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PaletteGroups(unittest.TestCase):
    def test_r1_pipeline_name_and_titles(self):
        R = run("const n = q => cpPipeRows(q).rows.map(x => x.proj + ':' + x.name);"
                "R.name = n('release'); R.ko = n('버그'); R.en = n('bug fix'); R.both = n('fix');"
                "R.hidden = [n('zebra-use'), n('zebra-rules'), n('zebra-task')];"
                "R.html = cpGroupsHtml('release', [], '').html;")
        self.assertEqual(R["name"], ["/w/app:release"])
        self.assertEqual(R["ko"], ["/w/app:bugfix"])
        self.assertEqual(R["en"], ["/w/app:bugfix"])
        self.assertEqual(R["both"], ["/w/app:bugfix", "/w/lib:hotfix"])   # rows from every project
        self.assertEqual(R["hidden"], [[], [], []])   # use / rules / stage task are never searched (rule 1)
        self.assertIn("Pipelines", R["html"])
        self.assertIn('title="/w/app">app<', R["html"])   # the row carries its project

    def test_r1_unknown_list_is_loading_not_empty(self):
        R = run("PLS.data['/w/lib'] = undefined; const g = cpPipeRows('nothing'); R.wait = g.wait;"
                "R.html = cpGroupsHtml('nothing', [], '').html;"
                "PLS.projs = null; R.none = cpPipeRows('x').wait;")
        self.assertTrue(R["wait"])
        self.assertIn("Loading…", R["html"])
        self.assertNotIn("No matches.", R["html"])
        self.assertTrue(R["none"])

    def test_r2_tool_kind_scope_dedupe(self):
        R = run("R.ids = cpToolRows('review').rows.map(x => x.id); R.html = cpGroupsHtml('reviewer', [], '').html;")
        self.assertEqual(R["ids"], ["t1", "t2"])   # duplicate id listed once
        self.assertIn("Agent · project", R["html"])
        self.assertIn("ailg-pi", R["html"])

    def test_r3_project_rows(self):
        R = run("R.rows = cpProjRows('app').rows.map(x => x.p); R.html = cpGroupsHtml('lib', [], '').html;")
        self.assertEqual(R["rows"], ["/w/app"])
        self.assertIn("Projects", R["html"])
        self.assertIn(">/w/lib<", R["html"])

    def test_r5_order_cap_and_empty_query(self):
        R = run("PLS.data['/w/app'].pipelines.push({name: 'app-deploy', title: 'Deploy'});"
                "TOOLS.items = Array.from({length: 9}, (_, i) => ({id: 'k' + i, name: 'app-tool-' + i, kind: 'cmd', scope: 'user'}));"
                "const g = cpGroupsHtml('app', cpMatch('app', SESS), '');"
                "R.order = (g.html.match(/<div class=cmdkg>[^<]*/g) || []).map(s => s.slice(17));"
                "R.kinds = g.rows.map(x => x.cpk || 'sess'); R.more = (g.html.match(/<div class=cmdkmore>[^<]*/) || [''])[0].slice(20);"
                "const e = cpGroupsHtml('', SESS, ''); R.empty = e.rows.map(x => x.cpk || 'sess'); R.emptyHead = e.html.indexOf('cmdkg') >= 0;"
                "R.selKept = cpGroupsHtml('app', cpMatch('app', SESS), 'tool:k3').sel;")
        self.assertEqual(R["order"], ["Sessions", "Pipelines", "Tools", "Projects"])
        self.assertEqual(R["kinds"].count("tool"), 8)
        self.assertEqual(R["more"], "+1 more")
        self.assertEqual(R["kinds"][0], "sess")
        self.assertEqual(R["empty"], ["sess"])
        self.assertFalse(R["emptyHead"])
        self.assertEqual(R["selKept"], R["kinds"].index("tool") + 3)   # selection follows the row key, not the index

    def test_files_group_last_and_absent_without_40e(self):
        # File history R1: «Files» (40e fhRows) is appended after Projects; without 40e the groups are unchanged.
        R = run("R.before = cpGroupsHtml('app', [], '').rows.map(x => x.cpk);"
                "globalThis.fhRows = q => ({rows: [{cpk: 'file', key: '/w/app/a.py', p: '/w/app/a.py', rel: 'a.py', proj: 'app',"
                " t: 0, n: 2}], wait: false, err: false, note: ''});"
                "const g = cpGroupsHtml('app', [], '');"
                "R.order = (g.html.match(/<div class=cmdkg>[^<]*/g) || []).map(s => s.slice(17)); R.kinds = g.rows.map(x => x.cpk);")
        self.assertNotIn("file", R["before"])
        self.assertEqual(R["order"], ["Projects", "Files"])
        self.assertEqual(R["kinds"][-1], "file")
        self.assertEqual(R["kinds"][:-1], R["before"])   # earlier row indices stay the same

    def test_file_row_edit_count_singular(self):
        # «1 edit», not «1 edits»; other counts stay plural.
        R = run("R.one = cpItemRow({cpk: 'file', key: 'k', p: '/w/a.py', rel: 'a.py', proj: 'app', t: 0, n: 1}, 0, false);"
                "R.two = cpItemRow({cpk: 'file', key: 'k', p: '/w/a.py', rel: 'a.py', proj: 'app', t: 0, n: 2}, 0, false);")
        self.assertIn("app · 1 edit<", R["one"])
        self.assertIn("app · 2 edits<", R["two"])

    def test_r5_names_escaped_and_tabs_off_hide_group(self):
        R = run("R.html = cpGroupsHtml('x', [], '').html;"
                "TABS_OFF = JSON.stringify(['tools', 'pipe', 'struct']);"
                "R.off = [cpPipeRows('app'), cpToolRows('app'), cpProjRows('app')];"
                "R.offHtml = cpGroupsHtml('app', [], '').html;")
        self.assertIn("&lt;x&gt;", R["html"])
        self.assertNotIn("<x>", R["html"])
        self.assertEqual(R["off"], [None, None, None])
        self.assertEqual(R["offHtml"], '<div class=cmdke>No matches.</div>')

    def test_r1_r2_r3_dispatch(self):
        R = run("cpGoItem({cpk: 'pipe', proj: '/w/app', name: 'bugfix'});"
                "cpGoItem({cpk: 'proj', p: '/w/lib'});"
                "cpGoItem({cpk: 'tool', id: 't2'}); TOOLF = {id: 't2'}; cpGoItem({cpk: 'tool', id: 't2'});"
                "setTimeout(() => { R.log = LOG.slice(); }, 1);")
        self.assertEqual(R["log"][:7], ["mv:pipe", "pick:/w/app:bugfix", "str:/w/lib", "mv:struct",
                                        "tlv:tools", "open:t2", "tlv:tools"])   # an already open row is not toggled shut
        self.assertEqual(R["log"][7:], ["scroll", "focus", "scroll", "focus"])


if __name__ == "__main__":
    unittest.main()
