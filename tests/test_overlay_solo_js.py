"""One page overlay at a time (web/js/92-mainview-tabs.js ovCloseAll and its openers).

⚠#bell / #vwb / #gear stop propagation, so the alarm, saved views and UIPOPS popovers never saw each other's outside
click and stacked; keyboard openers (tlq «?», «Runs», help) had no outside click at all. Also: digit/`?` shortcuts are
dead under the Quota modal (SDRW_OPEN) and ⌘K does not open the palette over Settings. Node with stubs; no live files."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import js_all, js_fn
from tests._node import node_e


def run(code):
    r = subprocess.run(node_e(code), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def line(pat):
    """One top-level statement line from the concatenated web/js (same bytes as the PAGE)."""
    m = re.search(pat, js_all(), re.M)
    if m is None:
        raise LookupError("web/js: no line " + pat)
    return m.group(0)


def keydown(marker):
    """The `document.addEventListener('keydown', ...)` block that contains `marker`."""
    s = js_all()
    at = s.index(marker)
    i = s.rindex("document.addEventListener('keydown'", 0, at)
    return s[i:s.index("\n});", at) + 4]


# UIPOPS popovers backed by OPEN; alarm and saved views as flags.
OV = r"""
const R = {}, OPEN = {};
const UIPOPS = [];
function popReg(id, inside, close){ UIPOPS.push({ id, inside, close }); }
const popIsOpen = id => !!OPEN[id];
const softErr = () => {};
let alarmOpen = false, vwOpen = false;
function openAlarm(f){ alarmOpen = f === undefined ? !alarmOpen : f; }
function vwPaint(){}
const document = { activeElement: null, body: {} };
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OvCloseAll(unittest.TestCase):
    def ov(self, body):
        return run(OV + js_fn("ovCloseAll") + "\n" + js_fn("vwClose") + "\n"
                   + "popReg('a', '#a', f => { OPEN.a = false; R.aBack = f; }); popReg('b', '#b', f => { OPEN.b = false; R.bBack = f; });\n"
                   + "function all(){ OPEN.a = OPEN.b = true; alarmOpen = vwOpen = true; }\n"
                   + body + "\nR.st = {a: !!OPEN.a, b: !!OPEN.b, alarm: alarmOpen, vw: vwOpen};"
                   + "process.stdout.write(JSON.stringify(R));")

    def test_no_keep_closes_everything(self):
        r = self.ov("all(); ovCloseAll();")
        self.assertEqual(r["st"], {"a": False, "b": False, "alarm": False, "vw": False})
        self.assertIs(r["aBack"], False)   # no focus jump to the popover's opener

    def test_keep_popover(self):
        r = self.ov("all(); ovCloseAll('a');")
        self.assertEqual(r["st"], {"a": True, "b": False, "alarm": False, "vw": False})

    def test_keep_alarm(self):
        r = self.ov("all(); ovCloseAll('alarm');")
        self.assertEqual(r["st"], {"a": False, "b": False, "alarm": True, "vw": False})

    def test_keep_vw(self):
        r = self.ov("all(); ovCloseAll('vw');")
        self.assertEqual(r["st"], {"a": False, "b": False, "alarm": False, "vw": True})

    def test_focus_inside_alarm_keeps_it(self):
        # Alarm card actions switch views: the alarm the person is working in stays open.
        r = self.ov("all(); document.activeElement = {closest: s => s === '#alarm' ? {} : null}; ovCloseAll();")
        self.assertEqual(r["st"], {"a": False, "b": False, "alarm": True, "vw": False})

    def test_focus_on_alarm_panel_itself_closes_it(self):
        # openAlarm focuses #alarm itself; counting that kept the alarm under «?» help and across view switches.
        r = self.ov("all(); document.activeElement = {id: 'alarm', closest: s => s === '#alarm' ? {} : null}; ovCloseAll('kbhelp');")
        self.assertEqual(r["st"], {"a": False, "b": False, "alarm": False, "vw": False})

    def test_focus_elsewhere_closes_alarm(self):
        r = self.ov("all(); document.activeElement = {closest: () => null}; ovCloseAll('kbhelp');")
        self.assertEqual(r["st"], {"a": False, "b": False, "alarm": False, "vw": False})


@unittest.skipUnless(shutil.which("node"), "node not installed")
class MvCloseOverlays(unittest.TestCase):
    def test_view_switch_closes_overlays_and_export_menu(self):
        r = run(OV + js_fn("ovCloseAll") + "\n" + js_fn("vwClose") + "\n" + js_fn("mvCloseOverlays") + "\n"
                + "const ARCH = {xm: '/repo'}; popReg('a', '#a', () => { OPEN.a = false; });"
                + "OPEN.a = true; alarmOpen = vwOpen = true; mvCloseOverlays();"
                + "process.stdout.write(JSON.stringify({xm: ARCH.xm, a: !!OPEN.a, alarm: alarmOpen, vw: vwOpen}));")
        self.assertEqual(r, {"xm": "", "a": False, "alarm": False, "vw": False})


# The bell / saved-views button handlers, evaluated from their own source lines.
OPENERS = r"""
const EL = { bell: {}, vwb: {} };
document.getElementById = id => EL[id] || null;
const vwb = EL.vwb;
const ev = () => ({ stopPropagation(){} });
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class AlarmVsSavedViews(unittest.TestCase):
    def openers(self, body):
        return run(OV + OPENERS + js_fn("ovCloseAll") + "\n" + js_fn("vwClose") + "\n"
                   + line(r"^document\.getElementById\('bell'\)\.onclick=.*$") + "\n"
                   + line(r"^if\(vwb\) vwb\.onclick = .*$") + "\n"
                   + body + "\nprocess.stdout.write(JSON.stringify({alarm: alarmOpen, vw: vwOpen}));")

    def test_bell_closes_saved_views(self):
        self.assertEqual(self.openers("vwOpen = true; EL.bell.onclick(ev());"), {"alarm": True, "vw": False})

    def test_saved_views_close_alarm(self):
        self.assertEqual(self.openers("alarmOpen = true; EL.vwb.onclick(ev());"), {"alarm": False, "vw": True})

    def test_bell_toggle_closes_only_itself(self):
        self.assertEqual(self.openers("EL.bell.onclick(ev()); EL.bell.onclick(ev());"), {"alarm": False, "vw": False})


# Timeline «?» (tlqp) and «Runs» (tlplhp): popGet opens, popHide closes, both registered in UIPOPS.
TL = r"""
const T = s => s, esc = s => String(s), NL = '\n', tlHelpText = () => 'help';
const btn = () => ({ setAttribute(){} });
const EL = { tlq: btn(), tlplhb: btn() };
document.getElementById = id => EL[id] || null;
function popGet(id){ OPEN[id] = true; return { setAttribute(){}, querySelectorAll: () => [] }; }
function popHide(id){ OPEN[id] = false; }
function popAnchor(){}
function tlPlHeadFill(){}
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TimelinePopovers(unittest.TestCase):
    def tl(self, body):
        names = ("ovCloseAll", "vwClose", "tlqClose", "tlqToggle", "tlPlHeadClose", "tlPlHeadToggle")
        return run(OV + TL + "\n".join(js_fn(n) for n in names) + "\n"
                   + "popReg('tlqp', '#tlqp, #tlq', tlqClose); popReg('tlplhp', '#tlplhp, #tlplhb', tlPlHeadClose);\n"
                   + body + "\nprocess.stdout.write(JSON.stringify({q: !!OPEN.tlqp, runs: !!OPEN.tlplhp, alarm: alarmOpen}));")

    def test_runs_closes_help(self):
        self.assertEqual(self.tl("tlqToggle(EL.tlq); tlPlHeadToggle(EL.tlplhb);"), {"q": False, "runs": True, "alarm": False})

    def test_help_closes_runs_and_alarm(self):
        self.assertEqual(self.tl("alarmOpen = true; tlPlHeadToggle(EL.tlplhb); tlqToggle(EL.tlq);"),
                         {"q": True, "runs": False, "alarm": False})


# 98-a11y shortcuts and the 40-sessions ⌘K palette handler.
KEYS = r"""
const LOG = [], H = [];
let ISPOP = false, ISWP = false, ISBP = false, wkOn = false, cpOn = false, cpRows = [], cpSel = 0, SDRW_OPEN = false;
const OPEN = {};
const tourIsOpen = () => false, kbTyping = () => false, softErr = () => {};
const popIsOpen = id => !!OPEN[id];
const kbHelpOpen = () => { LOG.push('help'); }, kbHelpClose = () => {}, kbHelpYield = () => {};
const setMainView = v => LOG.push('mv:' + v);
const cpOpen = () => { cpOn = true; LOG.push('palette'); }, cpClose = () => { cpOn = false; LOG.push('palette-close'); };
const CFGM = { hidden: true };
const MVB = [{ dataset: { mv: 'pipe' } }, { dataset: { mv: 'time' } }];
const document = { addEventListener: (t, f) => H.push(f),
  getElementById: id => id === 'cfgm' ? CFGM : null,
  querySelectorAll: s => s === '#mvw .mvb' ? MVB : [] };
function fire(o){ const e = Object.assign({ key: '', code: '', target: { tagName: 'BODY' }, defaultPrevented: false,
  preventDefault(){ this.defaultPrevented = true; } }, o); H.forEach(f => f(e)); }
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ModalShortcuts(unittest.TestCase):
    def keys(self, body):
        return run(KEYS + js_fn("kbKey") + "\n"
                   + keydown("if(/^[1-9]$/.test(k)){") + "\n" + keydown("Cmd+K (mac)") + "\n"
                   + "const R = {};" + body + "process.stdout.write(JSON.stringify(R));")

    def test_quota_modal_blocks_digits_and_help(self):
        R = self.keys("SDRW_OPEN = true; fire({key: '2'}); fire({key: '?'}); R.modal = LOG.slice(); LOG.length = 0;"
                      "SDRW_OPEN = false; fire({key: '2'}); R.free = LOG.slice();")
        self.assertEqual(R["modal"], [])
        self.assertEqual(R["free"], ["mv:time"])   # control: same key switches the view without the modal

    def test_cmd_k_not_over_settings(self):
        R = self.keys("CFGM.hidden = false; fire({key: 'k', metaKey: true}); R.cfg = LOG.slice(); LOG.length = 0;"
                      "CFGM.hidden = true; fire({key: 'k', metaKey: true}); R.free = LOG.slice(); LOG.length = 0;"
                      "CFGM.hidden = false; fire({key: 'k', metaKey: true}); R.close = LOG.slice();")
        self.assertEqual(R["cfg"], [])
        self.assertEqual(R["free"], ["palette"])
        self.assertEqual(R["close"], ["palette-close"])   # an open palette still closes on ⌘K


# Real DOM-like dispatch: window capture, document capture, document bubble, each in registration (= file) order.
LAYERS = r"""
const LOG = [], W = [], DC = [], DB = [];
const window = { addEventListener: (t, f, c) => W.push(f) };
const document = { activeElement: null, addEventListener: (t, f, c) => (c ? DC : DB).push(f), getElementById: id => EL[id] || null };
const QBOX = { id: 'cmdkq', focus(){ document.activeElement = this; } };
const EL = { cmdkq: QBOX };
function press(o){
  const e = Object.assign({ key: 'Escape', target: {}, isComposing: false, keyCode: 0, defaultPrevented: false, stop: 0,
    preventDefault(){ this.defaultPrevented = true; }, stopPropagation(){ this.stop = Math.max(this.stop, 1); }, stopImmediatePropagation(){ this.stop = 2; } }, o);
  for(const q of [W, DC, DB]){ for(const f of q){ if(e.stop === 2) return e; f(e); } if(e.stop) return e; }
  return e;
}
let cpOn = false, cpSel = 0, cpRows = ['r0', 'r1', 'r2'], UCF = null, alarmOpen = false, PLRUN = null, PLPSK = null, PLRV = null, vwOpen = false;
const OPEN = {}, UIPOPS = [{ id: 'pop', close(){ OPEN.pop = false; LOG.push('pop'); } }];
const popIsOpen = id => !!OPEN[id], ucfIme = () => false, softErr = () => {};
function ucfDone(){ UCF = null; LOG.push('dialog'); }
function cpClose(){ cpOn = false; LOG.push('palette'); }
function cpPaint(){} function cpGo(r){ LOG.push('go:' + r); }
function openAlarm(){ alarmOpen = false; LOG.push('alarm'); }
function plRunClose(){ PLRUN = null; LOG.push('run'); }
function vwClose(){ vwOpen = false; LOG.push('vw'); }
"""


def layers(body):
    """Registration order is taken from the concatenated page, so a moved listener changes the result."""
    s = js_all()
    parts = [line(r"^  window\.addEventListener\('keydown', ucfKey, true\);$"), line(r"^window\.addEventListener\('keydown', cpEsc, true\);$"),
             line(r"^document\.addEventListener\('keydown', vwEsc, true\);$"),
             line(r"^document\.addEventListener\('keydown', e => \{ if\(PLRUN && .*$"),
             re.search(r"^document\.addEventListener\('keydown', e => \{\n  if\(e\.key !== 'Escape'\) return;\n  for\(const q of UIPOPS\).*?^\}, true\);", s, re.S | re.M).group(0),
             keydown("if(e.key !== 'Escape' || !alarmOpen"), keydown("Cmd+K (mac)")]
    parts.sort(key=s.index)
    return run(LAYERS + "\n".join(js_fn(n) for n in ("ucfKey", "cpEsc", "cpTab", "vwEsc")) + "\n" + "\n".join(parts)
               + "\nconst R = {};" + body + "process.stdout.write(JSON.stringify(R));")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PaletteKeys(unittest.TestCase):
    def test_esc_closes_the_palette_only(self):
        R = layers("for(const [k, on] of [['alarm', () => { alarmOpen = true; }], ['pop', () => { OPEN.pop = true; }], ['run', () => { PLRUN = {}; }]]){"
                   " cpOn = true; on(); press(); R[k] = LOG.splice(0); press(); R[k + '2'] = LOG.splice(0); }")
        for k in ("alarm", "pop", "run"):
            self.assertEqual(R[k], ["palette"])
            self.assertEqual(R[k + "2"], [k])   # the layer below still takes the next Esc

    def test_open_dialog_wins_then_palette(self):
        R = layers("cpOn = true; UCF = {mode: 'confirm'}; press(); R.first = LOG.splice(0); press(); R.second = LOG.splice(0);")
        self.assertEqual(R, {"first": ["dialog"], "second": ["palette"]})

    def test_ime_esc_closes_nothing(self):
        R = layers("cpOn = alarmOpen = OPEN.pop = true; press({isComposing: true}); press({keyCode: 229}); R.log = LOG;")
        self.assertEqual(R["log"], [])

    def test_enter_opens_the_focused_row(self):
        R = layers("const row = i => ({closest: s => s === '.cmdki[data-i]' ? {getAttribute: () => String(i)} : null}); cpOn = true;"
                   "press({key: 'Enter', target: row(1)}); press({key: 'Enter', target: QBOX}); R.go = LOG.splice(0);"
                   "cpSel = 0; press({key: 'ArrowDown', target: row(1)}); R.sel = cpSel; R.foc = document.activeElement === QBOX;"
                   "cpRows = []; press({key: 'Enter'}); R.none = [LOG, cpOn];")
        self.assertEqual(R["go"], ["go:r1", "go:r1"])
        self.assertEqual((R["sel"], R["foc"]), (2, True))
        self.assertEqual(R["none"], [[], True])

    def test_tab_wraps_inside(self):
        R = layers("const mk = id => ({id, offsetParent: {}, focus(){ document.activeElement = this; }}); const a = mk('a'), b = mk('b'), z = mk('z');"
                   "EL.cmdk = {querySelectorAll: () => [a, b, z], contains: x => [a, b, z].includes(x)}; cpOn = true;"
                   "const go = (from, o) => { document.activeElement = from; const e = press(Object.assign({key: 'Tab'}, o)); return [document.activeElement.id, e.defaultPrevented]; };"
                   "R.t = [go(z), go(a, {shiftKey: true}), go({id: 'body'}), go(a), go(b, {shiftKey: true})]; cpOn = false; R.off = go(z);")
        self.assertEqual(R["t"], [["a", True], ["z", True], ["a", True], ["a", False], ["b", False]])
        self.assertEqual(R["off"], ["z", False])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SavedViewsKeyboard(unittest.TestCase):
    def test_esc_closes_the_list_and_returns_focus(self):
        R = layers("EL.vwb = {id: 'vwb', focus(){ document.activeElement = this; }}; vwOpen = alarmOpen = true; press(); R.a = LOG.splice(0); R.foc = document.activeElement.id;"
                   "vwOpen = true; UCF = {mode: 'confirm'}; press(); R.b = LOG.splice(0); cpOn = true; press(); R.c = LOG.splice(0);")
        self.assertEqual(R, {"a": ["vw"], "foc": "vwb", "b": ["dialog"], "c": ["palette"]})

    PAINT = r"""
const R = {}, T = s => s, esc = s => String(s), FOC = [];
let VS = [{n: 'one'}, {n: 'two'}, {n: 'three'}], vwOpen = true, mainView = 'chat', APPLIED = [];
const vwLoad = () => VS.slice(), vwStore = a => { VS = a; }, vwSaveVis = () => {}, vwApply = it => APPLIED.push(it.n), uiConfirm = async () => true;
const kbHold = (...s) => FOC.push('hold:' + s[0]);
const B = {hidden: false, at: {}, setAttribute(k, v){ this.at[k] = v; }, focus(){ FOC.push('vwb'); }};
const P = {hidden: true, _h: '', rows: {}, contains: () => false,
  set innerHTML(h){ this._h = h; this.rows = {}; for(const c of ['vwn', 'vwx']) this.rows['.' + c] = [...h.matchAll(new RegExp('<button type=button class=' + c + ' data-([nx])="(\\d+)"', 'g'))]
    .map(m => ({dataset: {[m[1]]: m[2]}, focus(){ FOC.push(c + m[2]); }})); },
  querySelectorAll(s){ return this.hidden ? [] : this.rows[s] || []; }};
const document = {activeElement: null, getElementById: id => ({vwb: B, vwpop: P})[id] || null};
const ev = {stopPropagation(){}};
"""

    def test_rows_are_buttons_and_delete_moves_focus(self):
        R = run(self.PAINT + js_fn("vwPaint") + r"""
(async () => {
  vwPaint(); R.open = B.at['aria-expanded']; R.html = P._h; R.n = [P.rows['.vwn'].length, P.rows['.vwx'].length];
  await P.rows['.vwx'][1].onclick(ev); R.mid = [VS.map(x => x.n), FOC.splice(0)];
  await P.rows['.vwx'][1].onclick(ev); R.last = [VS.map(x => x.n), FOC.splice(0)];
  P.rows['.vwn'][0].onclick(ev); R.pick = [APPLIED, vwOpen, B.at['aria-expanded'], FOC.splice(0)];
  vwOpen = true; vwPaint(); await P.rows['.vwx'][0].onclick(ev); R.none = [B.hidden, P.hidden, B.at['aria-expanded'], FOC.splice(0)];
  process.stdout.write(JSON.stringify(R));
})();""")
        self.assertEqual((R["open"], R["n"]), ("true", [3, 3]))
        self.assertIn('aria-label="Delete this view: one"', R["html"])
        self.assertEqual(R["mid"], [["one", "three"], ["vwn1"]])
        self.assertEqual(R["last"], [["one"], ["vwn0"]])
        self.assertEqual(R["pick"], [["one"], False, "false", ["vwb"]])
        self.assertEqual(R["none"], [True, True, "false", ["hold:#vwsave:not([hidden])"]])


if __name__ == "__main__":
    unittest.main()
