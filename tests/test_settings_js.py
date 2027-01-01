"""Settings modal (web/js/90-settings.js + 90b-mypref.js): dependent rows disabled, per-kind alert rows only under
«사용자 지정», «고급» fold for server rows. One node run with stubbed globals (no live browser data)."""
import json
import os
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BODY = r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const js = f => fs.readFileSync(path.join(ROOT, 'web', 'js', f), 'utf8');
const mem = {};
const c = {T, KE, U, softErr: () => {}, fetchErrMsg: () => 'net', tabGet: (k, d) => d,
  lsGet: (k, d) => k in mem ? mem[k] : d, lsSet: (k, v) => { mem[k] = String(v); return true; },
  lsDel: k => { delete mem[k]; return true; },
  esc: s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'),
  matchMedia: () => ({matches: false, addEventListener: () => {}}),
  document: {documentElement: {dataset: {}, style: {p: {}, setProperty(k, v){ this.p[k] = v; }, removeProperty(k){ delete this.p[k]; }}}, getElementById: () => null, querySelector: () => null},
  APOL: {preset: 'imp', group: true, kinds: {}}, apolOf: () => 'badge', unreadOnly: false,
  NTF: false, ntfOn(){ return this.NTF; }, ntfPref: () => ({visible: false}), ntfHint: () => '',
  mainView: 'ov', PLFIT: [], plAfterPaint(box){ this.PLFIT.push([box, this.document.documentElement.style.p['--fs']]); },
  SVSW: {mode: 'auto', goal: null}, SVST: {}, SVERR: '', LANG: LANG0,
  UIS: {getItem: k => k in mem ? mem[k] : null, setItem: (k, v) => { mem[k] = String(v); }, removeItem: k => { delete mem[k]; }},
  acctList: () => [{label: 'main', primary: true}, {label: 'work'}], mainAcct: () => '', TE: r => r.err,
  tlHours: 6, TL_RSP: [['1', 'x1']], TL_EVERY: [[0, 'Manual']], tlRpSpeed: '1', tlAuto: 0, rangeLbl: h => h + 'h',
  TLG_BASES: [['wt', 'Uncommitted']], tlgBase: 'wt', tlAgDesc: true};
c.ntfOn = c.ntfOn.bind(c); c.plAfterPaint = c.plAfterPaint.bind(c);
vm.createContext(c);
vm.runInContext('Date.now = () => 1790000000000', c);   // fixed clock inside the context (its own Date)
vm.runInContext(js('90-settings.js') + '\n' + js('90b-mypref.js') + '\n' + js('90c-features.js'), c);
const R = {};
const row = (h, lab) => { const i = h.indexOf('<b>' + lab + '</b>'); return i < 0 ? '' : h.slice(h.lastIndexOf('<div class="cfgr', i), h.indexOf('</div></div>', i)); };
R.alImp = vm.runInContext('cfgPaneAl()', c);
c.APOL.preset = 'custom'; c.NTF = true;
R.alCustom = vm.runInContext('cfgPaneAl()', c);
R.svAuto = row(vm.runInContext('cfgPaneSv()', c), '목표 소진율');
c.SVSW = {mode: 'off', goal: null};
R.svOff = row(vm.runInContext('cfgPaneSv()', c), '목표 소진율');
R.osvOff = row(R.alImp, '탭이 보일 때도 알림');
R.osvOn = row(R.alCustom, '탭이 보일 때도 알림');
vm.runInContext("MPSRV = {ok: true, keys: {viewer_me: {value: 'me', default: '', src: 'default'}, port: {value: 8799, default: 8799, src: 'default'},"
  + " compact_history: {value: [['2026-09-01', 5]], default: [], src: 'file'}, saver_hook_dir: {value: '/x', default: '/x', src: 'default'}}, path: '/h/.mb/config.local.json'}; MPSRV_AT = 1790000000000;", c);
vm.runInContext("MPSRV.features = [{id: 'retro', title: 'Insights', set: true, deps: []}]", c);
R.ft = vm.runInContext('cfgPaneFt()', c);
vm.runInContext("mpfPane = () => '<i>FEAT</i>'", c);   // sentinel: «Preferences» must not render the feature toggles
R.me = vm.runInContext('cfgPaneMe()', c);
mem['chouette.cfgadv'] = '1';
R.meOpen = vm.runInContext('cfgPaneMe()', c);
// saver mode row: one bar, «목표 시각» reveals the HH:MM input without sending
c.SVSW = {mode: 'auto', goal: null};
R.mode0 = row(vm.runInContext('cfgPaneSv()', c), '작동 모드');
R.paneSv = vm.runInContext('cfgPaneSv()', c);
const sent = []; c.svSet = b => { sent.push(b); };
vm.runInContext("cfgActs().svm('pace')", c);
R.modePick = row(vm.runInContext('cfgPaneSv()', c), '작동 모드');
c.SVSW = {mode: 'pace', until: '18:30', goal: null};
R.modePace = row(vm.runInContext('cfgPaneSv()', c), '작동 모드');
vm.runInContext("cfgActs().svm('auto')", c);
// «목표 한도 도달 시» saves on click like the other saver rows: uiConfirm must not be called
let UIC = 0; c.uiConfirm = async () => { UIC++; return false; };
vm.runInContext("cfgActs().svl('block')", c);
R.svSent = sent; R.svConf = UIC;
vm.runInContext('SVOK = 1', c);
R.svOk = vm.runInContext('cfgPaneSv()', c);
vm.runInContext("SVOK = 0; SVERR = '저장 실패: x'", c);
R.svErr = vm.runInContext('cfgPaneSv()', c);
// «글자 크기»: fsPref normalisation, setFs writes --fs + mbFs, app-head seed agrees with fsPref
const st = c.document.documentElement.style;
R.fsNorm = ['90', '100', '110', '125', 'abc', '120', ''].map(v => { mem.mbFs = v; return vm.runInContext('fsPref()', c); });
delete mem.mbFs; R.fsNone = vm.runInContext('fsPref()', c);
vm.runInContext('setFs(110)', c); R.fs110 = [st.p['--fs'], mem.mbFs];
vm.runInContext('setFs(100)', c); R.fs100 = ['--fs' in st.p, 'mbFs' in mem];
// Pipelines open: the cards are measured again in the same click, not on another tab nor in «Harness report» (no canvas there)
const feed = {id: 'feed', querySelector: s => s === '.plcv' && c.CANVAS}, byId = c.document.getElementById; c.document.getElementById = id => id === 'feed' ? feed : null;
R.fsFit = [['ov', true], ['pipe', true], ['pipe', false]].map(([v, cv]) => { c.mainView = v; c.CANVAS = cv; c.PLFIT.length = 0;
  vm.runInContext('setFs(125)', c); vm.runInContext('setFs(100)', c); return c.PLFIT.map(x => [x[0] === feed, x[1] || '']); });
c.mainView = 'ov'; c.document.getElementById = byId;
Object.assign(c, {sesdrPinned: () => false, wkSide: () => true, BURN_OPEN: false, TERM_APP: 'auto'});
R.disp = vm.runInContext('cfgPaneDisp()', c);
R.fsRow = row(R.disp, '글자 크기');
R.panes = ['cfgPaneDisp', 'cfgPaneMe', 'cfgPaneAl', 'cfgPaneSv', 'cfgPaneTl', 'cfgPaneFt'].map(f => [f, vm.runInContext(f + '()', c)]);
R.menu = ['Display', 'Alerts', 'Saver mode', 'Timeline', 'Preferences', 'Features', 'Diagnostics', 'Saved views'].map(x => T(x));
delete mem.mbStartView; vm.runInContext("cfgActs().mpv('token')", c); R.mpv = mem.mbStartView;
const seed = fs.readFileSync(path.join(ROOT, 'web', 'app-head.js'), 'utf8').split('\n').find(l => l.includes('UIS.mbFs'));
R.fsSeed = ['90', '100', '110', '125', 'abc', undefined].map(v => {
  const hp = {}, h = {UIS: v === undefined ? {} : {mbFs: v}, document: {documentElement: {style: {setProperty: (k, x) => { hp[k] = x; }}}}};
  vm.createContext(h); vm.runInContext(seed, h);
  if(v === undefined) delete mem.mbFs; else mem.mbFs = v;
  return [hp['--fs'] === undefined ? 1 : +hp['--fs'], vm.runInContext('fsPref()', c) / 100];
});
// paintCfg categories per saverSwitch reply; a saved «sv» tab falls back to «Display» once the pane is gone
const box = {querySelector: () => null, contains: () => false};
c.document.getElementById = id => id === 'cfgm' ? {hidden: false} : id === 'cfgbox' ? box : null;
c.vwLoad = () => [];
vm.runInContext("cfgShell = (cats, cat) => { SEEN = [cats.map(x => x[0]), cat]; return ''; }; cfgBind = () => {}; CFGCAT = 'sv';", c);
R.cats = [{mode: 'auto', hook: true}, {mode: 'auto', hook: false}, {mode: 'auto'}, null].map(sw => { c.SVSW = sw; return vm.runInContext('paintCfg(); SEEN', c); });
process.stdout.write(JSON.stringify(R));
"""


def _run(lang):
    src = i18n_prelude("'%s'" % lang, ("T", "KE", "U")) + "const ROOT = %s, LANG0 = '%s';\n" % (json.dumps(ROOT), lang) + BODY
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SettingsPane(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = _run("ko")
        cls.EN = _run("en")

    def test_kind_rows_only_custom(self):
        self.assertNotIn("data-ak=", self.R["alImp"])
        self.assertEqual(self.R["alCustom"].count('data-ak="ask:'), 3)   # badge · list · hide
        self.assertIn("알림 목록에 보일 카드", self.R["alImp"])
        self.assertNotIn("알람", self.R["alImp"])

    def test_visible_row_depends_on_notify(self):
        self.assertIn(" dis", self.R["osvOff"])
        self.assertIn("disabled", self.R["osvOff"])
        self.assertNotIn("disabled", self.R["osvOn"])

    def test_goal_row_depends_on_auto(self):
        self.assertNotIn("disabled", self.R["svAuto"])
        self.assertIn("목표 없음", self.R["svAuto"])
        self.assertIn('<button disabled class="strp', self.R["svOff"])
        self.assertIn("<input disabled", self.R["svOff"])

    def test_advanced_fold(self):
        me = self.R["me"]
        self.assertNotIn("터미널 연동", me)
        self.assertNotIn("data-mpgo", me)
        self.assertIn("<details class=mpadv>", me)
        adv = me[me.index("<details"):me.index("</details>")]
        for k in ("port", "saver_hook_dir"):
            self.assertIn('data-mpin="%s"' % k, adv)
        self.assertNotIn('data-mpin="compact_history"', me)    # display-only
        self.assertIn("자동 압축 이력", adv)
        self.assertLess(me.index('data-mpin="viewer_me"'), me.index("<details"))
        self.assertIn("<details class=mpadv open>", self.R["meOpen"])

    def test_mode_row_merged(self):
        m0, pick, pace = self.R["mode0"], self.R["modePick"], self.R["modePace"]
        for v in ('auto', 'pace', 'on1', 'on4', 'off'):
            self.assertIn('data-svm="%s"' % v, m0)
        self.assertLess(m0.index('data-svm="pace"'), m0.index('data-svm="on1"'))
        self.assertLess(m0.index('data-svm="on4"'), m0.index('data-svm="off"'))
        self.assertNotIn("svpt", m0)
        self.assertNotIn("<b>목표 시각</b>", self.R["paneSv"])   # no separate row any more
        self.assertIn("id=svpt", pick)
        self.assertIn('class="strp on" data-svm="pace"', pick)
        self.assertNotIn('data-svp="clear"', pick)
        self.assertIn('value="18:30"', pace)
        self.assertIn('data-svp="clear"', pace)
        self.assertEqual(self.R["svSent"], [{"mode": "auto"}, {"limit": "block"}])   # picking 목표 시각 sends nothing; limit saves on click
        self.assertEqual(self.R["svConf"], 0)

    def test_saver_tab_only_without_hook_is_dropped(self):
        full = ["disp", "al", "sv", "tl", "me", "ft"]
        with_hook, without, old_server, unknown = self.R["cats"]
        self.assertEqual(with_hook, [full, "sv"])
        self.assertEqual(without, [[c for c in full if c != "sv"], "disp"])
        self.assertEqual(old_server, [full, "sv"])   # no `hook` key: unknown, not «no hook»
        self.assertEqual(unknown, [full, "sv"])      # null = demo, state error or before the first poll

    def test_saver_saved_note(self):
        self.assertIn("— 적용됨 · 모든 세션", self.R["svOk"])
        self.assertIn("— 저장 실패: x", self.R["svErr"])
        self.assertNotIn("적용됨", self.R["svErr"])

    def test_text_size(self):
        self.assertEqual(self.R["fsNorm"], [90, 100, 110, 125, 100, 100, 100])
        self.assertEqual(self.R["fsNone"], 100)
        self.assertEqual(self.R["fs110"], ["1.1", "110"])
        self.assertEqual(self.R["fs100"], [False, False])   # 100 = nothing stored, no --fs
        self.assertEqual(self.R["fsFit"], [[], [[True, "1.25"], [True, ""]], []])   # after --fs is set, each way
        for n in (90, 100, 110, 125):
            self.assertIn('data-fs="%d"' % n, self.R["fsRow"])
        for a, b in self.R["fsSeed"]:   # first-paint seed == fsPref, or the page flashes
            self.assertEqual(a, b)

    def test_display_has_moved_rows(self):
        # R1: start view, moon mark, tab order, main account and reset render at the end of «Display»
        d = self.R["disp"]
        for k in ("data-k=mpv", 'data-mpt="reset"', "data-k=mpma", 'data-mpr="go"'):
            self.assertIn(k, d)
        self.assertLess(d.index("<b>터미널 연동</b>"), d.index("<b>시작 화면</b>"))
        self.assertGreater(d.index('data-mpr="go"'), max(d.index(k) for k in ("data-k=mpv", 'data-mpt="reset"', "data-k=mpma")))
        self.assertEqual(self.R["mpv"], "token")

    def test_pref_pane_slim(self):
        # R2: «Preferences» keeps only server and Claude Code rows
        me = self.R["me"]
        for k in ("<i>FEAT</i>", "data-k=mpv", "data-k=mpmoon", "data-k=mpma", "data-mpt=", "data-mpr=", "class=cfgs"):
            self.assertNotIn(k, me)
        self.assertIn("서버 항목은 config.local.json 에 쓰고 재시작 후 적용됩니다.", me)
        # R2: the file path is the intro's tooltip, not a line of its own (one line too many scrolled the pane at 1920x900)
        self.assertIn('<div class=cfgpd title="파일: /h/.mb/config.local.json">', me)
        self.assertNotIn("<code>/h/.mb/config.local.json</code>", me)
        self.assertIn('data-k=mpf value="retro"', self.R["ft"])

    def test_no_heading_repeats_menu(self):
        # R3: no subheading inside a pane repeats a left-menu name, in ko and en
        for R in (self.R, self.EN):
            self.assertEqual(len(R["panes"]), 6)
            for name, h in R["panes"] + [["cfgPaneFt real", R["ft"]]]:
                for m in R["menu"]:
                    self.assertNotIn("<div class=cfgs>" + m, h, (name, m))
        self.assertIn("Features", self.EN["menu"])
        self.assertIn("기능", self.R["menu"])

if __name__ == "__main__":
    unittest.main()
