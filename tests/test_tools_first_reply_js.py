"""Tools list and Harness report under a resting pointer: the first /api/harness and /api/verdict-guide replies paint, a refresh does not.
47b hnLoad · 47g hnNxLoad pass `fill` to 47a tlPaint / 48 plPaint, which skip the open-tooltip hold for it and keep the focus guard."""
import json
import os
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_switch
from tests._load import ROOT, js_fn
from tests._node import node_e
from tests.test_harness_js import _STUB

# OUT = list paints, PL = arguments plPaint got, HOVER = pointer rests on a titled cell; row() rebuilds like innerHTML does (old node gone).
_ENV = """
var FEATS = {}, OUT = [], PL = [], REPLY = null, HOVER = {}, POP = false;
globalThis.setTimeout = () => 0;
const cell = (tid) => ({dataset: tid ? {tid} : {}, isConnected: true, closest: s => s === '.tvw' ? {} : null,
  matches: s => !!tid && s === '.tvwr[data-tid]', focus(){ document.activeElement = this; }});
const BODY = {closest: () => null, isConnected: true};
let ROW = cell('b');
const document = {activeElement: BODY, hidden: false, addEventListener(){}, getElementById: () => ({}),
  querySelector: s => s === '.tvw [title]:hover' ? HOVER : null, querySelectorAll: s => s === '.tvwr[data-tid]' ? [ROW] : []};
function tbSlot(){} function paintMcpConn(){}
function paintTools(){ OUT.push('paint'); ROW.isConnected = false; if(document.activeElement === ROW) document.activeElement = BODY; ROW = cell('b'); }
function plPaint(...a){ PL.push(a); } function popIsOpen(id){ return POP && id === 'plevp'; }
fetch = async u => ({status: 200, json: async () => { if(REPLY === null) throw new Error('x'); return REPLY; }});
mainView = 'tools';
const load = async v => { REPLY = v; const n = OUT.length; await hnLoad(PLS.proj, true); return OUT.length - n; };
const guide = async v => { REPLY = v; const n = OUT.length; await hnNxLoad(); return OUT.length - n; };
const OK = {ok: true, events: []}, SCAN = {ok: true, events: [], scanning: true}, BAD = {ok: false, msg: 'm'};
"""


def _js(body, pre=""):
    src = _STUB.replace("function plPaint(){ PAINTS++; }", "") + i18n_switch() + _ENV
    for n in ("47a-tools-tab.js", "47b-harness.js", "47g-harness-next.js"):
        with open(os.path.join(ROOT, "web", "js", n), encoding="utf-8") as f:
            src += f.read() + "\n"
    src += js_fn("tvwRepaint") + "\n" + pre + "\n(async () => { const R = await (async () => { " + body + " })(); console.log(JSON.stringify(R)); })();"
    r = subprocess.run(node_e(src), capture_output=True, text=True, encoding="utf-8", timeout=30)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FirstReplyUnderHover(unittest.TestCase):
    def test_first_harness_reply_paints_refresh_holds(self):
        self.assertEqual(_js("return [await load(OK), await load(OK), await load(BAD)];"), [1, 0, 0])

    def test_first_failure_and_recovery_paint_repeated_failure_holds(self):
        self.assertEqual(_js("return [await load(BAD), await load(BAD), await load(OK), await load(BAD)];"), [1, 0, 1, 0])

    def test_scan_paints_first_and_last_reply_only(self):
        self.assertEqual(_js("return [await load(SCAN), await load(SCAN), await load(SCAN), await load(OK), await load(OK)];"), [1, 0, 0, 1, 0])

    def test_reply_for_another_project_holds(self):
        self.assertEqual(_js("REPLY = OK; const p = hnLoad('/w/a', true); PLS.proj = '/w/b'; await p; return OUT;"), [])

    def test_first_guide_reply_paints_per_language(self):
        r = _js("const g = {hook_missing: {who: 'self'}}, a = await guide(g), b = await guide(g); LANG = 'en'; return [a, b, await guide(g)];")
        self.assertEqual(r, [1, 0, 1])   # the second call finds the guide loaded

    def test_empty_or_failed_guide_holds(self):
        self.assertEqual(_js("const a = await guide(null); LANG = 'en'; return [a, await guide({})];"), [0, 0])

    def test_state_poll_holds_while_hovering(self):
        self.assertEqual(_js("await load(OK); OUT.length = 0; tlPoll(); const a = OUT.length; HOVER = null; tlPoll(); return [a, OUT.length];"), [0, 1])

    def test_focused_row_keeps_focus(self):
        r = _js("document.activeElement = ROW; const old = ROW, n = await load(OK), f = document.activeElement;"
                " return [n, f !== old, f === ROW, f.dataset.tid];")
        self.assertEqual(r, [1, True, True, "b"])

    def test_other_focused_control_still_holds(self):
        r = _js("const c = cell(''); document.activeElement = c; return [await load(OK), await guide({x: {who: 'self'}}), document.activeElement === c];")
        self.assertEqual(r, [0, 0, True])

    def test_pipelines_tab_gets_the_poll_flag_and_fill(self):
        r = _js("mainView = 'pipe'; PLVIEW = 'harness'; await load(OK); await load(OK); await guide({x: {who: 'self'}});"
                " POP = true; LANG = 'en'; await guide({x: {who: 'self'}}); return PL;")
        self.assertEqual(r, [[True, True], [True, False], [True, True], [True, True]])   # last: «Evaluation» popover open


# The real 48 plPaint + paintPipe on a fake feed: BOX counts rebuilds, HOVER = pointer on a titled cell of the report, body text changes per paint.
_REPORT = """
mainView = 'pipe'; PLVIEW = 'harness';
var PLDRAG = null, DRAGCLS = false, NOW_BODY = 0, REBUILD = 0;
document.body = Object.assign(BODY, {classList: {contains: () => DRAGCLS}});
const BOX = {set innerHTML(h){ REBUILD++; this._h = h; }, contains: () => true, querySelectorAll: () => [],
  querySelector(s){ return s === '.hnw [title]:hover' ? HOVER : s === '.plw' && this._h ? {style: {setProperty(){}}} : null; }};
document.getElementById = () => BOX;
const inHnw = tag => ({tagName: tag, attributes: [], hasAttribute: () => false, closest: s => s === '.hnw' || s === '.plw' ? {} : null});
function plLoadProjs(){} function plLoad(){} function plViewSeg(){ return ''; } function plChips(){ return ''; } function plHnOn(){ return true; }
function plRefresh(){} function plDraftSet(){} function hnHtml(){ return 'body ' + (++NOW_BODY); }
const rl = async v => { REPLY = v; const n = REBUILD; await hnLoad(PLS.proj, true); return REBUILD - n; };
const rg = async v => { REPLY = v; const n = REBUILD; await hnNxLoad(); return REBUILD - n; };
"""


def _js_report(body):
    return _js(body, _REPORT + "\n".join(js_fn(n) for n in ("plFocusKey", "paintPipe", "plPaint", "plPoll")))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ReportFirstReplyUnderHover(unittest.TestCase):
    def test_first_reply_paints_refresh_holds(self):
        self.assertEqual(_js_report("return [await rl(OK), await rl(OK), await rl(BAD)];"), [1, 0, 0])

    def test_scan_paints_first_and_last_reply_only(self):
        self.assertEqual(_js_report("return [await rl(SCAN), await rl(SCAN), await rl(OK), await rl(OK)];"), [1, 0, 1, 0])

    def test_first_failure_replaces_loading_repeated_failure_holds(self):
        self.assertEqual(_js_report("return [await rl(BAD), await rl(BAD), await rl(OK), await rl(BAD)];"), [1, 0, 1, 0])

    def test_first_guide_reply_paints(self):
        self.assertEqual(_js_report("return [await rg({x: {who: 'self'}}), await rg({x: {who: 'self'}})];"), [1, 0])

    def test_state_poll_holds_while_hovering(self):
        self.assertEqual(_js_report("await rl(OK); REBUILD = 0; plPoll(); const a = REBUILD; HOVER = null; plPoll(); return [a, REBUILD];"), [0, 1])

    def test_focus_select_and_drag_holds_win(self):
        # HOVER off: only the hold under test can stop the paint; the SELECT is the «Next step» draft's recipient picker
        r = _js_report("HOVER = null; const out = []; const go = async () => { HN.data = {}; out.push(await rl(OK)); };"
                       " for(const t of ['DIV', 'SELECT', 'TEXTAREA']){ document.activeElement = inHnw(t); await go(); }"
                       " document.activeElement = BODY; PLDRAG = {}; await go(); PLDRAG = null; DRAGCLS = true; await go(); DRAGCLS = false; await go(); return out;")
        self.assertEqual(r, [0, 0, 0, 0, 0, 1])

    def test_open_popover_select_wins_over_fill(self):
        r = _js_report("POP = true; const pick = {tagName: 'SELECT', closest: s => s === '.plw' ? {} : null}; document.activeElement = pick;"
                       " const a = await rg({x: {who: 'self'}}); return [a, document.activeElement === pick];")
        self.assertEqual(r, [0, True])


if __name__ == "__main__":
    unittest.main()
