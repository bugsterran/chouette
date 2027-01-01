"""Sessions drawer one-line rows (web/js/40b sessRowHtml / sessXRow / sessXToggle / sessClick, CSS 92-sessions-drawer.css).
R6: collapsed row = dot · project · branch · state word · now line · ×N · age · «Work log» · terminal, no detail lines;
    a click on the row toggles aria-expanded and the full card, kept per key in UIS chouette.sesx.
R7: controls (terminal, «Work log», to-do chip, other buttons) never toggle; «Work log» opens the work log.
R8: working = 1px ring on four sides with no fill, needs you = red ring, ended = dimmed; no side stripe, no animation."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_saver_quota_js import i18n, jconst

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FNS = ("lsGet", "lsSet", "lsDel", "plStrip", "cpKey", "ago", "plNowSt", "sessStop", "sessStopLbl", "wfRunning", "waitOnLabel", "plNowWord", "plNowTone", "sessRowHtml", "sessXSet", "sessXToggle",
       "sessXSt", "sessXSubN", "sessXRow", "sessClick")

STUBS = r"""
var document = {documentElement: null, getElementById: () => null};
let STORE = {}, SESS = [], cpFlash = '', sessHover = true, sessDirty = true, built = 0, opened = [];
const UIS = {getItem: k => k in STORE ? STORE[k] : null, setItem: (k, v) => { STORE[k] = String(v); }, removeItem: k => { delete STORE[k]; }};
const NL = '\n';
function softErr(){}
function U(n, u){ return n + u; }
function acctTip(){ return ''; } function sessCardTip(x){ return x.cwd || ''; } function isIdle(){ return false; } function markMin(){ return 0; }
function acctRowCls(){ return ''; } function aiLogo(p){ return '<i class=ailg>' + (p || 'cc') + '</i>'; }
function termBtnHtml(x){ return '<button class=stm data-term="' + x.sid + '">T</button>'; }
function gmsRun(){ return []; } function plPrLive(){ return true; }
function nowlTxt(x){ return x.nowl ? x.nowl : ''; }
function sessIdRow(){ return '<div class=sx>ID</div>'; } function sessStateRow(){ return '<div class=sx2>ST</div>'; }
function sessTaskHtml(){ return '<div class=sq>TASK</div>'; } function sessTreeHtml(){ return '<div class=stree>TREE</div>'; }
function stodoClick(e){ return !!(e.target.todo); }
function acctOthClick(){ return false; }
function sessOpenRow(cwd, sid){ opened.push([cwd, sid]); return true; }
function buildSessions(){ built++; }
const window = {getSelection: () => ''};
const R = {};
"""


def run(body):
    src = (STUBS + i18n() + "\nLANG = 'en';\n" + jconst("esc") + "\n" + jconst("PLNOW_AGMAX") + "\n" + jconst("PLNOW_ST") + "\n"
           + jconst("SESX_KEY") + "\nlet sesxRaw = null, sesxSet = new Set();\n" + jconst("SESX_END") + "\n"
           + "\n".join(js_fn(f) for f in FNS) + "\n" + body + "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


SCEN = r"""
const W = {sid: 'w1', cwd: '/r/app', project: 'app', branch: 'dev', state: 'tool', ageSec: 75, nowl: 'Edit · a.py',
           sub: [{tid: 't1', lab: 'x'}, {tid: 't1', lab: 'x'}, {aid: 'a2', lab: 'y'}], plat: 'cc'};
const N = {sid: 'n1', cwd: '/r/b', project: '<b>evil</b>', branch: 'main', state: 'ask', ageSec: 5, plat: 'pi'};
const E = {sid: 'e1', cwd: '/r/c', project: 'old', state: 'gone', plat: 'cx'};
const I = {sid: 'i1', cwd: '/r/d', project: 'quiet', state: 'wait', ageSec: 900};
SESS = [W, N, E, I];
R.w = sessRowHtml(W); R.n = sessRowHtml(N); R.e = sessRowHtml(E); R.i = sessRowHtml(I);
// toggle through the click handler: the row's toggle button
const el = (attrs, sel) => ({getAttribute: k => attrs[k] === undefined ? null : attrs[k], closest: s => sel(s)});
const row = el({'data-sxt': 's:w1'}, () => null);
const card = el({'data-scwd': '/r/app', 'data-ssid': 'w1'}, () => null);
const tgl = {closest: s => s === '.sxr[data-sxt]' ? row : null};
let stop = 0;
const ev = (t, d) => ({target: t, detail: d === undefined ? 1 : d, stopPropagation: () => { stop++; }});
sessClick(ev(tgl)); R.open1 = sessRowHtml(W); R.store1 = STORE['chouette.sesx']; R.built1 = built; R.hover = [sessHover, sessDirty];
sessClick(ev(tgl, 0)); R.open2 = sessRowHtml(W); R.store2 = STORE['chouette.sesx'] === undefined ? null : STORE['chouette.sesx'];
// controls: terminal, a non-toggle button, the to-do chip — none toggles
const term = {closest: s => s === '.sxr[data-sxt]' ? row : (s.indexOf('[data-term]') >= 0 ? {} : null)};
const btn = {closest: s => s === '.sxr[data-sxt]' ? row : (s.indexOf('button:not(.sxrb)') >= 0 ? {} : null)};
const todo = {todo: 1, closest: () => null};
sessClick(ev(term)); sessClick(ev(btn)); sessClick(ev(todo));
R.ctrl = STORE['chouette.sesx'] === undefined ? null : STORE['chouette.sesx'];
// «Work log» opens the work log for that card and does not toggle
const log = {closest: s => s === '.sxr .sxlog' ? {closest: () => card} : (s === '.sxr[data-sxt]' ? row : null)};
sessClick(ev(log)); R.opened = opened; R.logStore = STORE['chouette.sesx'] === undefined ? null : STORE['chouette.sesx'];
// a mouse click with text selected does not toggle
window.getSelection = () => 'abc'; sessClick(ev(tgl)); R.sel = STORE['chouette.sesx'] === undefined ? null : STORE['chouette.sesx'];
window.getSelection = () => '';
// persisted across a reload (fresh parse of the stored string); stale keys dropped on the next write
STORE['chouette.sesx'] = JSON.stringify(['s:gone-away', 's:n1']); sesxRaw = null;
R.reload = sessRowHtml(N).indexOf('aria-expanded=true') >= 0;
sessXToggle('s:w1'); R.pruned = JSON.parse(STORE['chouette.sesx']);
STORE['chouette.sesx'] = '{bad'; R.bad = sessRowHtml(W).indexOf('aria-expanded=false') >= 0;
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SessRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = run(SCEN)

    def test_r6_collapsed_row_fields(self):
        h = self.R["w"]
        for frag in ("class=sxr", "class=sd", "<span class=sxrn>app</span>", "<span class=sxrbr>dev</span>",
                     '<span class="sxrst stat-w is-work">Working</span>',
                     "<span class=sxrnow>Edit · a.py</span>", "<span class=sxrage>1m</span>", "class=sxlog", 'data-term="w1"'):
            self.assertIn(frag, h)
        self.assertIn(">×2</span>", h)            # t1 listed twice counts once + a2
        self.assertIn("aria-expanded=false", h)
        self.assertNotIn("stat-g", h)             # the state word alone carries the state

    def test_r6_collapsed_row_has_no_detail_lines(self):
        for k in ("w", "n", "e", "i"):
            for d in ("class=sx>", "class=sx2", "class=sq", "class=stree"):
                self.assertNotIn(d, self.R[k], k + " " + d)

    def test_r6_state_words(self):
        self.assertIn('<span class="sxrst stat-w is-need">Needs you</span>', self.R["n"])
        self.assertIn('<span class="sxrst stat-w is-idle">Ended</span>', self.R["e"])
        self.assertIn('<span class="sxrst stat-w is-idle">Idle</span>', self.R["i"])
        self.assertNotIn("×", self.R["n"])        # no subagents: no count
        self.assertNotIn("sxrage", self.R["e"])   # unknown age: no age, never 0s
        self.assertIn("<span class=sxrnow></span>", self.R["e"])

    def test_r6_name_escaped(self):
        self.assertIn("&lt;b&gt;evil&lt;/b&gt;", self.R["n"])
        self.assertNotIn("<b>evil", self.R["n"])

    def test_r6_toggle_and_persist(self):
        self.assertIn("aria-expanded=true", self.R["open1"])
        self.assertIn("sxo", self.R["open1"])
        for d in ("<div class=sx>ID", "<div class=sx2>ST", "<div class=sq>TASK", "<div class=stree>TREE"):
            self.assertIn(d, self.R["open1"])
        self.assertEqual(json.loads(self.R["store1"]), ["s:w1"])
        self.assertEqual(self.R["hover"], [False, False])   # the hover hold is lifted so the toggle paints now
        self.assertIn("aria-expanded=false", self.R["open2"])   # keyboard click (detail 0) collapses again
        self.assertIsNone(self.R["store2"])
        self.assertTrue(self.R["reload"])
        self.assertEqual(self.R["pruned"], ["s:n1", "s:w1"])
        self.assertTrue(self.R["bad"])

    def test_r7_controls_do_not_toggle(self):
        self.assertIsNone(self.R["ctrl"])
        self.assertIsNone(self.R["logStore"])
        self.assertIsNone(self.R["sel"])
        self.assertEqual(self.R["opened"], [["/r/app", "w1"]])

    def test_r8_row_classes(self):
        self.assertIn("sxk-work", self.R["w"])
        self.assertIn("sxk-need", self.R["n"])
        self.assertIn("sxk-end", self.R["e"])
        self.assertIn("sxk-idle", self.R["i"])


class SessRowsCss(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "web", "css", "92-sessions-drawer.css"), encoding="utf-8") as fh:
            self.css = fh.read()

    def rule(self, sel):
        m = re.search(re.escape(sel) + r"\{([^}]*)\}", self.css)
        self.assertIsNotNone(m, sel)
        return m.group(1)

    def test_r8_work_ring_no_fill(self):
        b = self.rule("html[data-ui=next] #sess .sxw.sxk-work")
        self.assertNotIn("background", b)                                           # border only: the row keeps the drawer fill
        self.assertIn("inset 0 0 0 1px var(--stat-work-edge", b)
        self.assertNotIn("animation", b)

    def test_r8_need_red_and_end_dim(self):
        self.assertIn("var(--stat-need", self.rule("html[data-ui=next] #sess .sxw.sxk-need"))
        self.assertIn("opacity", self.rule("html[data-ui=next] #sess .sxw:is(.sxk-end,.sxk-unk) > .sxr"))

    def test_r8_no_side_stripe(self):
        tail = re.sub(r"/\*.*?\*/", "", self.css[self.css.index("/* R6 one-line session row"):], flags=re.S)   # rules only, not comments
        self.assertNotRegex(tail, r"border-left\s*:|inset\s+\d+px\s+0\s+0")
        self.assertNotIn("animation", tail)

    def test_r6_row_height(self):
        self.assertIn("min-height:28px", self.rule("html[data-ui=next] #sess .sxr"))

    def test_r6_terminal_once_when_open(self):
        # only the card under an open summary hides its ›_; the summary row's own .sxr > .stm stays
        self.assertIn("display:none", self.rule("html[data-ui=next] #sess .sxw.sxo > .sx .stm"))
        self.assertNotRegex(self.css, r"\.sxr[^{]*\.stm\{[^}]*display:none")


if __name__ == "__main__":
    unittest.main()
