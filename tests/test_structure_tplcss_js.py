"""«Stylesheets» panel of the template preview (web/js/81j1-structure-tplcss.js + the cache in 81j): pick list and search (R1),
a save drops every preview of the project (R2), missing files are named (R4), Esc closes only the panel (R4).
Node runs over the shipped functions with small DOM stubs — no server, no fetch."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import ROOT, js_fn
from tests._node import node_e

SRC = os.path.join(ROOT, "web", "js", "81j1-structure-tplcss.js")
FNS = ("strIsTpl", "strTplBtns", "strTplAdapt", "strTplKey", "strTplPut", "strTplGet", "strTplPost", "strTplCssSaved", "strTplHold", "strTplK2",
       "strTplNotes", "strTplBody", "strTplMount", "strTplEdit", "strTplSend", "strTplCssList", "strTplCssMove", "strTplCssSt", "strTplCssPath",
       "strTplCssSelHtml", "strTplCssAllHtml", "strTplCssBtn", "strTplCssToggle", "strTplCssFocus", "strTplCssClose", "strTplCssEsc",
       "strTplCssSync", "strTplCssPaint", "strTplCssPut", "strTplCssSave", "strSrcBtnClick")

PRE = r"""
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
let strTplv = 'prev', strTplChain = Promise.resolve();
const strTplC = {}, strTplGen = {}, strTplLoad = {}, STR_TPL_KEEP = 8, STR_TPL_MS = %d, STR_TPLCSS_ROWS = 200;
const strWins = {}, strTreeLs = {}, calls = [], gets = [], focused = [];
let strPop = null, paints = 0, onPaint = () => {}, reply = null;
const softErr = (t, e) => { throw e; }, fetchErrMsg = () => 'x';
const strPopPaint = () => { paints++; onPaint(); }, strTreeRedraw = () => { paints++; onPaint(); };
const getJSON = url => new Promise(res => gets.push({url, res}));
async function postJSON(url, body){ calls.push(body); return reply(body); }
const focusable = n => ({ focus: () => { focused.push(n); } });
const DOC = { activeElement: null, body: {}, querySelector: s => focusable(s) };
const strPopDoc = () => DOC;
const tick = () => new Promise(r => setTimeout(r, 5));
const page = (file, mock, css) => ({ok: true, html: '<p>' + file, mock: mock || {}, notes: [], css: css || [], cssMax: 12});
"""


def run(body, ms=0):
    src = (PRE.replace("%d", str(ms)) + i18n_prelude("'ko'", ("T", "TV")) + "\n".join(js_fn(f) for f in FNS)
           + "\n(async () => { const R = {};\n" + body
           + "\nprocess.stdout.write(JSON.stringify(R)); })().catch(e => { console.error(e); process.exit(1); });")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=30, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TplCss(unittest.TestCase):
    def test_r1_list_filter_order(self):
        r = run(r"""
const files = [{p: 'a/Main.CSS'}, {p: 'b/<x>"&.css'}, {p: 'c.css', sec: 1}, {p: 'd.css', st: 'D'}, {p: 'e.scss'}, {p: 'css/f.js'}, {p: 'b/new.css', st: 'A'}];
R.all = strTplCssList(files, ''); R.f = strTplCssList(files, ' MAIN '); R.none = strTplCssList(files, 'zzz');
const s = ['1', '2', '3'];
R.up = strTplCssMove(s, '3', 'up'); R.up0 = strTplCssMove(s, '1', 'up'); R.dn = strTplCssMove(s, '1', 'down'); R.dn0 = strTplCssMove(s, '3', 'down');
R.rm = strTplCssMove(s, '2', 'rm'); R.add = strTplCssMove(s, '4', 'add', 12); R.dup = strTplCssMove(s, '1', 'add', 12);
R.full = strTplCssMove(s, '4', 'add', 3); R.src = s;
const many = {ok: true, files: Array.from({length: 250}, (x, i) => ({p: 'm/' + i + '.css'}))};
R.many = strTplCssAllHtml(many, {sel: [], filt: '', busy: 0}, 12);
R.cap = strTplCssAllHtml({ok: true, files: files}, {sel: ['a/Main.CSS', 'q.css'], filt: '', busy: 0}, 2);
R.empty = strTplCssAllHtml({ok: true, files: []}, {sel: [], filt: '', busy: 0}, 12);
R.wait = strTplCssAllHtml(null, {sel: [], filt: '', busy: 0}, 12);
R.sel = strTplCssSelHtml(['b/<x>"&.css', 'n.css'], [{p: 'b/<x>"&.css', st: 'in'}], 0);
R.loading = strTplCssSelHtml(['n.css'], null, 0);
strTplC['/r\na.jsp'] = strTplAdapt(page('a', {}, [{p: 'x.css', st: 'in'}, {p: 'y.css', st: 'in'}]));
R.btn = strTplCssBtn({p: '/r', file: 'a.jsp'}); R.open = strTplCssBtn({p: '/r', file: 'a.jsp', css: {}});
R.btnWait = strTplCssBtn({p: '/r', file: 'b.jsp'}); strTplv = 'src'; R.btnSrc = strTplCssBtn({p: '/r', file: 'a.jsp'});
""")
        self.assertEqual(r["all"], ["a/Main.CSS", 'b/<x>"&.css', "b/new.css"])     # locked, deleted and other types are not offered
        self.assertEqual((r["f"], r["none"]), (["a/Main.CSS"], []))
        self.assertEqual((r["up"], r["up0"]), (["1", "3", "2"], ["1", "2", "3"]))
        self.assertEqual((r["dn"], r["dn0"]), (["2", "1", "3"], ["1", "2", "3"]))
        self.assertEqual((r["rm"], r["add"], r["dup"]), (["1", "3"], ["1", "2", "3", "4"], ["1", "2", "3"]))
        self.assertEqual((r["full"], r["src"]), (["1", "2", "3"], ["1", "2", "3"]))
        self.assertEqual(r["many"].count("<input type=checkbox"), 200)
        self.assertIn("250개 중 앞 200개", r["many"])
        self.assertIn("2개까지입니다", r["cap"])
        self.assertEqual(r["cap"].count(" disabled>"), 2)                         # the two unchecked ones only
        self.assertIn('data-p="a/Main.CSS" checked>', r["cap"])
        self.assertIn("CSS 파일이 없습니다", r["empty"])
        self.assertIn("파일 목록을 읽는 중", r["wait"])
        for h in (r["cap"], r["sel"]):
            self.assertNotIn("<x>", h)
            self.assertIn("&lt;x&gt;&quot;&amp;.css", h)
        self.assertIn("적용됨", r["sel"])
        self.assertIn("아직 저장 안 됨", r["sel"])
        self.assertNotIn("아직 저장 안 됨", r["loading"])                          # states unknown while the preview loads
        self.assertIn(">스타일시트 2</button>", r["btn"])
        self.assertIn("aria-expanded=false", r["btn"])
        self.assertIn("aria-expanded=true", r["open"])
        self.assertEqual((r["btnWait"], r["btnSrc"]), ("", ""))

    def test_r2_save_drops_project_cache(self):
        r = run(r"""
// One popup window on a.jsp, repainted like 81b: k2 decides, a rebuild makes new elements.
const q = {p: '/r', file: 'a.jsp'};
let els = null, k2 = '';
onPaint = () => {
  const n = strTplK2(q); if(n === k2) return; k2 = n;
  if(els) els.ta.isConnected = false;
  const g = strTplGet(q.p, q.file); els = g ? {ifr: {}, ta: {isConnected: true, value: ''}, er: {}, nt: {}} : null;
  strTplMount({querySelector: s => els && ({'iframe.srtplf': els.ifr, 'textarea.srtplt': els.ta, '.srtple': els.er, '.srtpln': els.nt})[s] || null}, q);
};
strPop = {tree: q};
strTplC['/r\na.jsp'] = strTplAdapt(page('a', {v: 1})); strTplC['/r\nb.html'] = strTplAdapt(page('b')); strTplC['/r2\nc.jsp'] = strTplAdapt(page('c'));
onPaint();
R.k2a = k2;
strTplGet('/r', 'd.jsp');                                        // in flight before the save
els.ta.value = '{"v": 2}';                                       // typed, not sent yet
reply = b => b.css ? page('a+css', {v: 1}, b.css.map(p => ({p: p, st: 'in'}))) : page('a+css+mock', b.mock, [{p: 'x.css', st: 'in'}]);
q.css = {file: 'a.jsp', sel: ['x.css'], filt: '', busy: 0, err: '', max: 12};
const pan = {ownerDocument: DOC, contains: () => false, _h: {}, querySelector: () => ({contains: () => false, scrollTop: 0, focus: () => {}})};
await strTplCssSave(q, pan);
R.call = calls[0]; R.k2b = k2; R.closed = q.css; R.focus = focused.slice(-1)[0];
R.keys = Object.keys(strTplC).sort();
R.kept = els.ta.value;
await tick();
R.resent = calls.slice(1); R.frame = els.ifr.srcdoc;
gets[0].res(page('old d')); await tick();
R.old = !!strTplC['/r\nd.jsp']; R.gets = gets.length;
gets[1].res(page('new d', {}, [{p: 'x.css', st: 'in'}])); await tick();
R.now = strTplC['/r\nd.jsp'].html;
// A second save with nothing new typed posts no mock; a failed POST does not block the next one.
const n0 = calls.length;
reply = () => { throw new Error('down'); };
q.css = {file: 'a.jsp', sel: [], filt: '', busy: 0, err: ''};
await strTplCssSave(q, pan);
R.err = q.css && q.css.err; R.busy = q.css && q.css.busy; R.genErr = strTplGen['/r'];
reply = b => ({ok: false, msg: 'This stylesheet cannot be used: {file}', vars: {file: 'x/<b>.css'}});
await strTplCssSave(q, pan); R.refused = q.css.err;
reply = b => page('a', {v: 2}, []);
await strTplCssSave(q, pan); await tick();
R.last = calls.slice(n0); R.genOk = strTplGen['/r'];
// The notes line after a save names a pick that was left out by a cap.
reply = b => page('a', {v: 2}, [{p: 'x.css', st: 'in'}, {p: 'y.css', st: 'cap'}]);
q.css = {file: 'a.jsp', sel: ['x.css', 'y.css'], filt: '', busy: 0, err: ''};
await strTplCssSave(q, pan); R.capNote = strTplNotes(strTplC['/r\na.jsp']);
""")
        self.assertEqual(r["call"], {"path": "/r", "file": "a.jsp", "css": ["x.css"]})         # no mock key: the saved mock stays
        self.assertEqual((r["k2a"], r["k2b"]), ("tpl:prev1", "tpl:prev1:1"))
        self.assertEqual(r["keys"], ["/r\na.jsp", "/r2\nc.jsp"])
        self.assertIsNone(r["closed"])
        self.assertEqual(r["focus"], '#spbtn button[data-srb="tpl:css"]')
        self.assertEqual(r["kept"], '{"v": 2}')
        self.assertEqual(r["resent"], [{"path": "/r", "file": "a.jsp", "mock": {"v": 2}}])
        self.assertEqual(r["frame"], "<p>a+css+mock")
        self.assertFalse(r["old"])                                # a GET sent before the save is discarded and sent again
        self.assertEqual((r["gets"], r["now"]), (2, "<p>new d"))
        self.assertTrue(r["err"])
        self.assertEqual((r["busy"], r["genErr"]), (0, 1))
        self.assertEqual(r["refused"], "이 스타일시트는 쓸 수 없습니다: x/<b>.css")
        self.assertEqual([c.get("css") for c in r["last"]], [[], [], []])                       # unedited text is not posted
        self.assertEqual(r["genOk"], 2)
        self.assertIn('title="y.css">스타일시트 1개가 다 적용되지 않음', r["capNote"])

    def _wins(self, body):
        # N popup windows repainted like 81b, one server mock that fills a removed key back in; debounce 40 ms, replies 10 ms.
        return run(r"""
let saved = {a: 1};
const wait = ms => new Promise(r => setTimeout(r, ms)), wins = [], posts = () => calls.filter(b => !b.css);
const rep = f => page(f + JSON.stringify(saved), Object.assign({b: 0}, saved));
reply = async b => { if(!b.css) saved = b.mock || {a: 1}; const r = rep(b.file); await wait(10); return r; };
const add = file => { const w = {q: {p: '/r', file: file}, k: ''}; wins.push(w); strWins['w' + wins.length] = {_sp: {tree: w.q}}; return w; };
onPaint = () => wins.forEach(w => {
  const k = w.q.file + strTplK2(w.q); if(k === w.k) return; w.k = k;
  if(w.els) w.els.ta.isConnected = false;
  const g = strTplGet(w.q.p, w.q.file); w.els = g ? {ifr: {}, ta: {isConnected: true, value: ''}, er: {}, nt: {}, rs: {}} : null;
  strTplMount({querySelector: s => w.els && ({'iframe.srtplf': w.els.ifr, 'textarea.srtplt': w.els.ta, '.srtple': w.els.er, '.srtpln': w.els.nt, '.srtplr': w.els.rs})[s] || null}, w.q);
});
const type = (w, t) => { w.els.ta.value = t; w.els.ta.oninput(); };
const load = () => { gets.splice(0).forEach(x => x.res(rep(decodeURIComponent(x.url.split('file=')[1])))); return wait(1); };
const css = async () => strTplCssSaved('/r', 'a.jsp', strTplAdapt(await strTplPost({path: '/r', file: 'a.jsp', css: ['x.css']})));
""" + body, 40)

    def test_r2_posted_text_is_not_unsaved(self):
        r = self._wins(r"""
const w1 = add('a.jsp'), w2 = add('a.jsp'); onPaint(); await load();
type(w2, '{"a": 5}'); await wait(80);                            // the server answers with b filled back in
type(w1, '{"a": 9, "b": 0}'); await wait(80);
await css(); await wait(80);
R.saved = saved; R.posts = posts().length; R.shown = wins.map(w => JSON.parse(w.els.ta.value));
// Reply dropped by the sequence: its text was still saved.
type(w1, '{"a": 3}'); await wait(45); w1.q.tplUi.seq++; await wait(40);
await css(); await wait(80); R.dropped = posts().length;
// Invalid text and text typed while the save is on its way are kept; a reset is not undone.
type(w1, '{"a": '); await wait(60); await css(); await wait(60); R.bad = [w1.els.ta.value, !!w1.els.er.textContent, saved];
type(w1, '{"a": 7}'); await css(); await wait(80); R.late = [w1.els.ta.value, saved];
const c = css(); type(w1, '{"a": 8}'); w1.els.rs.onclick(); await c; await wait(80); R.reset = [JSON.parse(w1.els.ta.value), saved];
""")
        self.assertEqual((r["saved"], r["posts"]), ({"a": 9, "b": 0}, 2))
        self.assertEqual(r["shown"], [{"a": 9, "b": 0}] * 2)
        self.assertEqual(r["dropped"], 3)
        self.assertEqual(r["bad"], ['{"a": ', True, {"a": 3}])
        self.assertEqual(r["late"], ['{"a": 7}', {"a": 7}])
        self.assertEqual(r["reset"], [{"b": 0, "a": 1}, {"a": 1}])

    def test_two_windows_each_show_their_own_edit(self):
        r = self._wins(r"""
const w1 = add('a.jsp'), w2 = add('b.jsp'); onPaint(); await load();
type(w1, '{"a": 5}'); type(w2, '{"a": 6}'); await wait(120);
const seen = () => wins.map(w => [w.els.ta.value, w.els.ifr.srcdoc, w.els.er.textContent]);
R.edit = seen();
// A stylesheet save while both windows hold text that is not posted yet.
type(w1, '{"a": 7}'); type(w2, '{"a": 8}'); await css(); await load(); await wait(160); R.save = seen();
// Within one window the reply to an older edit does not paint over newer text.
const held = []; reply = b => new Promise(res => held.push(() => res(page(b.file + JSON.stringify(b.mock), b.mock))));
type(w1, '{"a": 1}'); await wait(50); type(w1, '{"a": 2}'); await wait(50);
held[0](); await wait(5); R.old = w1.els.ifr.srcdoc; held[1](); await wait(5); R.late = w1.els.ifr.srcdoc;
""")
        self.assertEqual(r["edit"], [['{"a": 5}', '<p>a.jsp{"a":5}', ""], ['{"a": 6}', '<p>b.jsp{"a":6}', ""]])
        self.assertEqual(r["save"], [['{"a": 7}', '<p>a.jsp{"a":7}', ""], ['{"a": 8}', '<p>b.jsp{"a":8}', ""]])
        self.assertEqual(r["old"], '<p>a.jsp{"a":7}')
        self.assertEqual(r["late"], '<p>a.jsp{"a":2}')

    def test_all_inlined_is_not_a_missing_part(self):
        # Labels in the form of structure_preview._Inline.label (checked there by test_all_inlined_label).
        r = run(r"""
const n = (...ls) => strTplNotes(strTplAdapt(Object.assign(page('h'), {notes: ls.map(l => typeof l === 'string' ? {k: 'assets', label: l, line: 0} : l)})));
R.none = ['css 3 inlined', 'img 1 inlined', 'css 3 inlined · img 12 inlined'].map(l => n(l));
R.some = ['css 1 not found', 'css 3 inlined · 1 not found', 'css 1 inlined · img 2 inlined · 1 too large', 'css 1 external'].map(l => n(l));
R.two = n('css 3 inlined', {k: 'dropped', label: 'script 2', line: 0});
R.other = n({k: 'tag', label: 'css 3 inlined', line: 4});
R.bare = strTplBody(strTplAdapt(Object.assign(page('h'), {notes: [{k: 'assets', label: 'css 3 inlined', line: 0}]})));
""")
        self.assertEqual(r["none"], ["", "", ""])
        for h in r["some"] + [r["other"]]:
            self.assertIn("그리지 않은 부분 1개", h)
        self.assertIn('title="script 2">그리지 않은 부분 1개', r["two"])
        self.assertNotIn("srtpln", r["bare"])

    def test_r2_edit_within_debounce_survives_preview_click(self):
        r = self._wins(r"""
const w = add('a.jsp'); onPaint(); await load();
type(w, '{"a": 2}'); delete strTplC['/r\na.jsp']; onPaint(); await load();     // «Preview» clicked, the GET returns first
R.text = w.els.ta.value; await wait(80); R.saved = saved; R.posts = posts().length; R.frame = w.els.ifr.srcdoc;
// The next «Preview» has nothing pending: the server's data is shown and nothing is posted.
delete strTplC['/r\na.jsp']; onPaint(); await load(); await wait(80); R.again = [posts().length, JSON.parse(w.els.ta.value)];
// Another file opened within the debounce: the edit goes to the file it was typed in.
type(w, '{"a": 4}'); w.q.file = 'b.jsp'; onPaint(); await load(); R.b = JSON.parse(w.els.ta.value); await wait(80);
R.last = posts().slice(1);
""")
        self.assertEqual(r["text"], '{"a": 2}')
        self.assertEqual((r["saved"], r["posts"]), ({"a": 2}, 1))
        self.assertEqual(r["frame"], '<p>a.jsp{"a":2}')
        self.assertEqual(r["again"], [1, {"b": 0, "a": 2}])
        self.assertEqual(r["b"], {"b": 0, "a": 2})
        self.assertEqual(r["last"], [{"path": "/r", "file": "a.jsp", "mock": {"a": 4}}])

    def test_r4_not_found_and_capped_shown(self):
        r = run(r"""
const css = [{p: 'ok.css', st: 'in'}, {p: 'old/<a>.css', st: 'gone'}, {p: 'big/<b>.css', st: 'cap'}, {p: 'u.css', st: 'zzz'}, {p: 'pic.css', st: 'img'}];
R.row = strTplCssSelHtml(css.map(x => x.p), css, 0);
R.bare = strTplBody(strTplAdapt(page('h', {}, css)));
R.full = strTplBody(strTplAdapt(page('h', {a: 1}, css)));
R.none = strTplBody(strTplAdapt(page('h', {}, [css[0], css[4]])));
""")
        self.assertIn("<small class=stcw>못 찾음</small>", r["row"])
        self.assertIn("<small class=stcw>한도 초과, 일부만 적용되거나 빠짐</small>", r["row"])
        self.assertIn("<small>적용됨, 일부 이미지 빠짐</small>", r["row"])
        self.assertIn("<small>적용됨</small>", r["row"])
        self.assertEqual(r["row"].count("<small"), 4)              # an unknown state says nothing
        for h in (r["bare"], r["full"]):
            self.assertIn("스타일시트 1개를 못 찾음", h)
            self.assertIn('title="old/&lt;a&gt;.css"', h)
            self.assertIn('title="big/&lt;b&gt;.css">스타일시트 1개가 다 적용되지 않음', h)
        self.assertIn("srtpl1", r["bare"])
        self.assertNotIn("srtpln", r["none"])

    def test_r4_esc_closes_panel_only(self):
        r = run(r"""
const q = {p: '/r', file: 'a.jsp'}, sp = {tree: q}; strPop = sp;
strTplC['/r\na.jsp'] = strTplAdapt(page('a', {}, [{p: 'x.css', st: 'in'}]));
R.shut = strTplCssEsc(sp);
const btn = {disabled: false, getAttribute: () => 'tpl:css', closest: () => btn};
strSrcBtnClick({target: btn});
R.opened = [q.css && q.css.sel, strTplv, focused.slice(-1)[0]];
q.css.busy = 1; R.busy = [strTplCssEsc(sp), !!q.css]; q.css.busy = 0;
R.first = strTplCssEsc(sp); R.css = q.css; R.focus = focused.slice(-1)[0];
R.second = strTplCssEsc(sp);
R.other = [strTplCssEsc(null), strTplCssEsc({text: {}})];
// Removed on a file change, in Source mode and while editing; kept while the preview reloads.
const mk = () => { q.css = {file: 'a.jsp', sel: [], filt: '', busy: 0, err: ''}; const el = {_c: q.css, _h: {}, gone: 0, remove(){ this.gone = 1; },
  querySelector: () => ({contains: () => false, scrollTop: 0}), ownerDocument: DOC};
  return {el, body: {querySelector: s => s === '.stc' ? (el.gone ? null : el) : {}}}; };
let m = mk(); strTplCssSync(m.body, q); R.same = m.el.gone;
delete strTplC['/r\na.jsp']; strTplCssSync(m.body, q); R.reload = m.el.gone;
m = mk(); strTplCssSync(m.body, Object.assign(q, {file: 'b.jsp'})); R.file = [m.el.gone, q.css]; q.file = 'a.jsp';
m = mk(); q.edit = {}; strTplCssSync(m.body, q); R.edit = m.el.gone; q.edit = null;
m = mk(); strTplv = 'src'; strTplCssSync(m.body, q); R.srcMode = m.el.gone;
""")
        self.assertFalse(r["shut"])
        self.assertEqual(r["opened"], [["x.css"], "prev", "#spbody .stcq"])      # Preview mode stays, the search has focus
        self.assertEqual(r["busy"], [True, True])
        self.assertTrue(r["first"])
        self.assertIsNone(r["css"])
        self.assertEqual(r["focus"], '#spbtn button[data-srb="tpl:css"]')
        self.assertFalse(r["second"])
        self.assertEqual(r["other"], [False, False])
        self.assertEqual((r["same"], r["reload"], r["file"], r["edit"], r["srcMode"]), (0, 0, [1, None], 1, 1))
        show = js_fn("strPopShow")                                                # the panel is asked before the window closes
        self.assertRegex(show, r"if\(strTplCssEsc\(w\._sp\)\)\{[^}]*return; \}[^\n]*\n\s*if\(srcEdEsc\(w\._sp\)\)")
        with open(os.path.join(ROOT, "web", "js", "35c-worklog-pop.js"), encoding="utf-8") as f:
            m = re.search(r"document\.addEventListener\('keydown', (e => \{\n[^\n]*in the popup, Esc.*?\n\})\);", f.read(), re.S)
        o = run("const ISPOP = false, diffClose = () => {}; let closed = 0; const strPopClose = () => { closed++; };\nconst esc1 = " + m.group(1) + r""";
const q = {p: '/r', file: 'a.jsp', css: {file: 'a.jsp', busy: 0}}; strPop = {tree: q};
esc1({key: 'a'}); R.key = [closed, !!q.css];
esc1({key: 'Escape'}); R.first = [closed, q.css]; esc1({key: 'Escape'}); R.second = closed;
""")
        self.assertEqual((o["key"], o["first"], o["second"]), ([0, True], [0, None], 1))   # overlay, focus outside the panel
        self.assertNotIn("strTplCssEsc", js_fn("strPopClose"))                    # the close button still closes the popup
        build = js_fn("strTplCssBuild")
        self.assertIn("ev.stopPropagation();", build)
        self.assertRegex(js_fn("strTreePaint"), r"strTplCssSync\(body, q\);[^\n]*\n\s*b\.innerHTML = strSrcBtns\(q\)")

    def test_t_literals_have_ko(self):
        with open(SRC, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("uiConfirm(", src)                       # the popup may be a child window
        lits = sorted(set(re.findall(r"\bT\('((?:[^'\\]|\\.)*)'\)", src))
                      | {"This stylesheet cannot be used: {file}", "Could not save the stylesheets."})
        self.assertGreater(len(lits), 20)
        for s, ko in run("R.l = %s.map(s => [s, T(s)]);" % json.dumps(lits))["l"]:
            self.assertNotEqual(s, ko, s)


if __name__ == "__main__":
    unittest.main()
