"""«Preferences» screen prefs (web/js/90b-mypref.js + 05-i18n.js mainView): normalisers, 'time' unhideable, day clamps,
start view 'last' default. One node run; UIS is an in-memory stub (no live browser data)."""
import json
import os
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude, i18n_switch
from tests._load import js_fn
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = i18n_prelude("'ko'", ("T", "KE", "TE")) + r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const R = {}, js = f => fs.readFileSync(path.join(ROOT, 'web', 'js', f), 'utf8');
const store = init => { const m = Object.assign({}, init);
  return {getItem: k => k in m ? m[k] : null, setItem: (k, v) => { m[k] = String(v); }, removeItem: k => { delete m[k]; }, _m: m,
          get mbMainView(){ return m.mbMainView; }, get mbStartView(){ return m.mbStartView; }, get mbTabsOff(){ return m.mbTabsOff; }, get mbLang(){ return m.mbLang; }}; };
function ctx(init, ss){
  const c = {T, TE, softErr: () => {}, UIS: store(init), sessionStorage: ss ? store(ss) : undefined, document: {documentElement: {dataset: {}}, getElementById: () => null}};
  vm.createContext(c); return c;
}
// mainView at load (05-i18n.js)
const mv = (init, ss) => { const c = ctx(init, ss); vm.runInContext(TABF + '\n' + js('05-i18n.js') + ';this.MV = mainView;', c); return c.MV; };
R.mv = [mv({}), mv({mbMainView: 'chat'}), mv({mbMainView: 'chat', mbStartView: 'last'}), mv({mbMainView: 'chat', mbStartView: 'token'}),
        mv({mbMainView: 'br', mbStartView: 'bogus'}), mv({mbStartView: 'fail'})];
// R1: no saved tab -> Overview (never feature-off); a saved tab still wins
R.mvOff = [mv({mbTabsOff: '["pipe"]'}), mv({mbMainView: 'work', mbTabsOff: '["pipe"]'}), mv({mbMainView: 'work'}), mv({mbTabsOff: '{bad'}),
           mv({mbMainView: 'time'}), mv({mbMainView: 'time', mbTabsOff: '["pipe"]'})];
// per tab: this tab's own view beats mbStartView and the shared last view; a bogus one falls through
R.mvTab = [mv({mbMainView: 'chat', mbStartView: 'token'}, {mbMainView: 'struct'}), mv({mbMainView: 'chat'}, {mbMainView: 'nope'})];
// 90b helpers
const c = ctx({}); vm.runInContext(js('90b-mypref.js') + ';this.X = {mpStart, mpOrder, mpOrderAct, mpTabs, mpStock, mpParse, MP_TABS};', c);
const X = c.X;
R.start = [X.mpStart(undefined), X.mpStart('last'), X.mpStart('retro'), X.mpStart('work'), X.mpStart('constructor')];
R.tabs0 = X.mpTabs();
c.UIS.setItem('mbTabs', JSON.stringify({order: ['retro', 'chat', 'nope', 'chat'], hide: ['time', 'chat', 'zz', 'chat']}));
R.tabs1 = X.mpTabs();
c.UIS.setItem('mbTabs', '{broken');
R.tabs2 = X.mpTabs();
// a full order saved before the Tools tab existed
c.UIS.setItem('mbTabs', JSON.stringify({order: ['chat', 'pipe', 'time', 'struct', 'br', 'token', 'hist', 'retro'], hide: ['retro']}));
R.tabs3 = X.mpTabs();
R.hideTime = X.mpOrderAct(X.mpOrder(null, X.MP_TABS, 'time'), X.MP_TABS, 'time', 'time', 'hide');
R.up = X.mpOrderAct(X.mpOrder(null, X.MP_TABS, 'time'), X.MP_TABS, 'time', 'time', 'up');
R.upTop = X.mpOrderAct(X.mpOrder(null, X.MP_TABS, 'time'), X.MP_TABS, 'time', 'ov', 'up');
R.allHidden = X.mpOrder({hide: X.MP_TABS}, X.MP_TABS, null);
R.stock = [X.mpStock(X.mpOrder(null, X.MP_TABS, 'time'), X.MP_TABS), X.mpStock(R.up, X.MP_TABS)];
R.parse = [X.mpParse('300', 300), X.mpParse('abc', 300)[0], X.mpParse('[["2026-09-01", 5]]', []), X.mpParse('[', [])[0], X.mpParse(' me ', 'x')];
// client copies of the prefs.py validators: the confirm preview is the stored value
const Y = vm.runInContext('({mpCheck, mpSrvErr})', c);
R.check = [Y.mpCheck('port', 1000), Y.mpCheck('port', 70000), Y.mpCheck('port', 8801), Y.mpCheck('port', 80)[0],
           Y.mpCheck('port', 8800), Y.mpCheck('port', 8800.5)[0], Y.mpCheck('viewer_me', '')[0], Y.mpCheck('default_room', 'a/b')[0],
           Y.mpCheck('default_room', 'cart'), Y.mpCheck('saver_hook_dir', 'rel/dir')[0], Y.mpCheck('saver_hook_dir', '~/a/../b')[0],
           Y.mpCheck('saver_hook_dir', '~/.claude/hooks'), Y.mpCheck('compact_history', []),
           Y.mpCheck('viewer_me', '   ')[0], Y.mpCheck('viewer_me', ' me '), Y.mpCheck('saver_hook_dir', '~foo/x')[0],
           Y.mpCheck('saver_hook_dir', '/' + 'a'.repeat(512))[0], Y.mpCheck('saver_hook_dir', '~'),
           Y.mpCheck('port', 99999), Y.mpCheck('cc_compact_window', 10), Y.mpCheck('cc_compact_window', 450000)];
R.srvErr = [Y.mpSrvErr('port must be an integer 1024..65535'), Y.mpSrvErr('weird')];
// «Preferences» Claude Code pane + confirm with other accounts' settings.json (stub renderers; no DOM)
Object.assign(c, {esc: s => String(s).replace(/</g, '&lt;'), cfgSet: (a, b, x) => '[' + a + '|' + b + '|' + x + ']', cfgSeg: (a, x) => x,
  cfgOpt: (a, v, l, on) => '<' + v + (on ? '*' : '') + '>', paintCfg: () => {}, fmtTok: String,
  uiConfirm: async (t, o) => { c.CONF = o.body; return false; }, postJSON: async () => ({ok: true})});
const cc = (accts) => { vm.runInContext('MPSRV = ' + JSON.stringify({ok: true, cc_path: '/p/settings.json',
  keys: {cc_auto_compact: {value: true, path: '/p/settings.json'}, cc_compact_window: {value: 450000, path: '/p/settings.json'}}}) + ';'
  + (accts ? 'MPSRV.cc_accts = ' + JSON.stringify(accts) + ';' : '') + "MPERR = {}; MPDONE = {}; MPACON = null; MPACD = {}; MPANOTE = '';", c); return vm.runInContext('mpCcPane()', c); };
const same = {label: 'work', path: '/w/settings.json', auto: true, window: 450000, err: null};
R.ccPane = [cc(null), cc([]), cc([same]), cc([Object.assign({}, same, {window: 300000})]), cc([Object.assign({}, same, {label: '<x>', err: 'symlink'})])];
// «Per account»: forced off shows the old note line; an err row shows its reason
cc([Object.assign({}, same, {window: 300000})]); R.ccOff = vm.runInContext('MPACON = false; mpCcPane()', c);
// dry preview lists only "change" rows, skipped rows name the reason; nothing changed -> note, no confirm, no real POST
const POSTS = []; let DRY = null;
c.postJSON = async (u, b) => { POSTS.push(b); return b.dry ? DRY : {ok: true, files: []}; };
const fl = (label, path, st, err) => ({label: label, path: path, primary: label === 'me', before: {auto: true, window: 450000},
  after: {auto: true, window: st === 'change' ? 300000 : 450000}, status: st, err: err || null});
cc([same, {label: 'gone', path: '/g/settings.json', auto: true, window: 450000, err: null}]);
DRY = {ok: true, dry: true, files: [fl('me', '/p/settings.json', 'same'), fl('work', '/w/settings.json', 'change'), fl('gone', '/g/settings.json', 'skipped', 'symlink')]};
c.CONF = null;
vm.runInContext('mpAcctApply()', c).then(() => {
  R.prev = c.CONF; R.prevPosts = POSTS.map(b => [b.key, b.dry, b.accts.length]); R.prevAuto = POSTS[0].accts.map(a => a.auto);
  POSTS.length = 0; c.CONF = null;
  DRY = {ok: true, dry: true, files: [fl('me', '/p/settings.json', 'same'), fl('gone', '/g/settings.json', 'skipped', 'symlink')]};
  return vm.runInContext('mpAcctApply()', c);
}).then(() => {
  R.none = [c.CONF, POSTS.length, vm.runInContext('MPANOTE', c), vm.runInContext('MPACON = true; mpCcPane()', c)];
  POSTS.length = 0;
  vm.runInContext("MPACD = {'/w/settings.json': {auto: true, win: '10'}}", c);
  return vm.runInContext('mpAcctApply()', c);
}).then(() => {
  R.badWin = [POSTS.length, vm.runInContext('mpErrTxt(MPERR.cc_acct1)', c)];
  POSTS.length = 0;
  cc([same, {label: 'gone', path: '/g/settings.json', auto: true, window: 450000, err: null}]);
  vm.runInContext("MPACD = {'/w/settings.json': {auto: false, win: '450000'}}", c);
  return vm.runInContext('mpAcctApply()', c);
}).then(() => {
  R.autoSent = POSTS[0].accts.map(a => a.auto);
  cc([Object.assign({}, same, {auto: false})]); c.CONF = null;
  return vm.runInContext("mpCcSet('cc_auto_compact', false)", c);
}).then(() => { R.ccConfSame = c.CONF; process.stdout.write(JSON.stringify(R)); });
cc([same, {label: 'bad', path: '/b/settings.json', auto: true, window: null, err: 'settings.json not found'}]);
vm.runInContext("mpCcSet('cc_auto_compact', false)", c);
R.ccConf = c.CONF;
// «Main account» select (acctList stub: null under 2 accounts); mpma writes / clears mbMainAcct and repaints
Object.assign(c, {cfgSel: (k, lab, items, cur) => k + '{' + items.map(x => c.esc(x[0]) + '=' + c.esc(x[1]) + (x[0] === cur ? '*' : '')).join(',') + '}',
  buildSessions: () => { c.RD = (c.RD || 0) + 1; }, sesdrBadge: () => { c.BD = (c.BD || 0) + 1; }});
c.acctList = () => null;
for(const f of ['mainAcct', 'mainAcctOk']) vm.runInContext(js('40b-sessions-list.js').match(new RegExp('^function ' + f + '\\(.*(?:\\n(?!function ).*)*', 'm'))[0], c);
R.maNone = vm.runInContext('mpMainAcctRow()', c);
c.acctList = () => [{label: 'me', primary: true}, {label: 'work'}, {label: '<x>'}];
R.maRow = vm.runInContext('mpMainAcctRow()', c);
c.UIS.setItem('mbMainAcct', 'work');
R.maSel = vm.runInContext('mpMainAcctRow()', c);
c.UIS.setItem('mbMainAcct', 'me');
R.maPrim = vm.runInContext('mainAcct()', c);
c.UIS.setItem('mbMainAcct', 'gone');
R.maGone = vm.runInContext('mainAcct()', c);
const A = vm.runInContext('mpActs()', c);
A.mpma('work'); R.maPut = c.UIS.getItem('mbMainAcct');
A.mpma(''); R.maClr = c.UIS.getItem('mbMainAcct'); R.maRd = c.RD;
// The old «Only main account» row is gone (replaced by the per-view account picker, 40b acctPickHtml)
R.omRow = vm.runInContext('mpMainAcctRow()', c); R.omAct = 'mpom' in A;
"""

TABS = ['ov', 'pipe', 'time', 'struct', 'tools', 'br', 'token', 'hist', 'retro', 'chat']

# R4: server setting via the shared uiConfirm; Cancel/Esc = old false branch, nothing posted before it resolves.
SRV = i18n_prelude("'en'", ("T", "KE", "TE")) + r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const R = {}, POSTS = [], ASK = [];
let PAINTS = 0, ANSWER = null;
const c = {T, TE, softErr: () => {}, UIS: {getItem: () => null, setItem(){}, removeItem(){}}, esc: String, setTimeout: () => 0,
  paintCfg: () => { PAINTS++; }, document: {documentElement: {dataset: {}}, getElementById: () => null, querySelector: () => ({value: '9000'})},
  uiConfirm: (t, o) => { ASK.push([t, o]); return new Promise(r => { ANSWER = r; }); },
  postJSON: async (u, b) => { POSTS.push([u, b]); return {ok: true, value: b.value}; }};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(ROOT, 'web', 'js', '90b-mypref.js'), 'utf8'), c);
const srv = () => vm.runInContext("MPSRV = {ok: true, keys: {port: {value: 8800, default: 8799, src: 'file'}}}; MPDRAFT.port = '9000';", c);
(async () => {
  srv(); let p = vm.runInContext("mpSrvSet('port', false)", c); await null; await null;
  R.pending = [ASK.length, POSTS.length, PAINTS, ASK[0][1].ok, /8800\n→ 9000/.test(ASK[0][1].body)];
  ANSWER(false); await p;
  R.cancel = [POSTS.length, PAINTS, vm.runInContext("'port' in MPDRAFT", c), vm.runInContext('Object.keys(MPBUSY).length', c)];
  srv(); ASK.length = 0; PAINTS = 0; p = vm.runInContext("mpSrvSet('port', false)", c); await null;
  ANSWER(true); await p;
  R.ok = [ASK.length, POSTS.map(x => [x[0], x[1].key, x[1].value]), PAINTS];
  process.stdout.write(JSON.stringify(R));
})();
"""

# A repaint during the confirm puts the stored value (or the draft) back into the input; GET is the file as it is now.
DRAFT = i18n_prelude("'en'", ("T", "KE", "TE")) + js_fn("fetchErrMsg") + r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const R = {}, ASK = [], POSTS = [], INP = {value: ''};
let GET = null, POST = null;
const c = {T, TE, fetchErrMsg, softErr: () => {}, UIS: {getItem: () => null, setItem(){}, removeItem(){}}, esc: String, setTimeout: () => 0,
  document: {documentElement: {dataset: {}}, getElementById: () => null, querySelector: () => INP},
  paintCfg: () => { INP.value = vm.runInContext("K in MPDRAFT ? MPDRAFT[K] : String(MPSRV.keys[K].value)", c); },
  uiConfirm: async (t, o) => { ASK.push(o.body); c.paintCfg(); return true; },
  getJSON: async () => GET(), postJSON: async (u, b) => { POSTS.push(b); return POST(b); }};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(ROOT, 'web', 'js', '90b-mypref.js'), 'utf8'), c);
const run = async (key, val, typed, call) => {
  c.K = key; ASK.length = POSTS.length = 0; INP.value = typed;
  vm.runInContext("MPDRAFT[K] = undefined; delete MPDRAFT[K]; MPERR = {}; MPDONE = {}; MPACON = null; MPSRV = " + JSON.stringify({ok: true, cc_path: '/p', keys: {[key]: val}}), c);
  await vm.runInContext(call, c);
  return {ask: ASK.slice(), posts: POSTS.slice(), draft: vm.runInContext("K in MPDRAFT ? MPDRAFT[K] : null", c), input: INP.value,
    err: vm.runInContext("MPERR[K] ? mpErrTxt(MPERR[K]) : ''", c)};
};
const port = {value: 8800, default: 8799, src: 'file'}, win = v => ({value: v, path: '/p'}), down = () => { throw new TypeError('Failed to fetch'); };
const APPLY = "mpCcSet('cc_compact_window', null)";
(async () => {
  POST = down;
  R.fail = await run('port', port, '9000', "mpSrvSet('port', false)");
  R.reset = await run('port', port, '9000', "mpSrvSet('port', true)");
  POST = b => ({ok: true, value: b.value, files: []});
  GET = () => ({ok: true, cc_path: '/p', keys: {cc_compact_window: win(300000)}});
  R.outside = await run('cc_compact_window', win(450000), '450000', APPLY);   // typed = cached, the file says 300000
  R.already = await run('cc_compact_window', win(450000), '300000', APPLY);   // typed = the file's own value
  GET = down;
  R.noread = await run('cc_compact_window', win(450000), '300000', APPLY);
  // a file that moved on since the preview: the server answers 409 {changed} (postJSON throws with the body)
  const moved = () => { const e = new Error('409'); e.status = 409; e.body = {ok: false, changed: true, err: 'file changed since the preview — open it again'}; throw e; };
  const file = (w, sha) => ({ok: true, cc_path: '/p', cc_base: {'/p': sha}, keys: {cc_compact_window: win(w)}});
  let gets = 0;
  GET = () => gets++ ? file(350000, 'B') : file(450000, 'A');
  POST = b => b.base['/p'] === 'B' ? {ok: true, value: b.value, files: []} : moved();
  const paint = c.paintCfg, ask = c.uiConfirm; R.typedUnder = [];
  c.uiConfirm = async (t, o) => { const v = await ask(t, o); R.typedUnder.push(INP.value); return v; };
  R.moved = await run('cc_compact_window', win(450000), '300000', APPLY);
  c.uiConfirm = ask; gets = 0;
  GET = () => gets++ ? file(300000, 'B') : file(450000, 'A');   // the other writer stored the same value
  R.movedSame = await run('cc_compact_window', win(450000), '300000', APPLY);
  gets = 0; GET = () => gets++ ? down() : file(450000, 'A');    // the second read fails: no preview of old values
  R.movedNoread = await run('cc_compact_window', win(450000), '300000', APPLY);
  // MPSRV replaced (another repaint's read) while the dialog is open
  GET = () => file(450000, 'A'); POST = b => ({ok: true, value: b.value, files: []});
  c.uiConfirm = async (t, o) => { vm.runInContext("MPSRV = Object.assign({}, MPSRV, {cc_base: {'/p': 'NEW'}})", c); return ask(t, o); };
  R.replaced = await run('cc_compact_window', win(450000), '300000', APPLY);
  GET = down;   // no fresh read: the cached base, still taken before the dialog
  const run2 = async () => { c.K = 'cc_compact_window'; POSTS.length = 0; INP.value = '300000';
    vm.runInContext('MPSRV = ' + JSON.stringify(file(450000, 'C')), c); await vm.runInContext(APPLY, c); return POSTS.slice(); };
  R.cachedBase = await run2();
  c.uiConfirm = ask;
  // «Per account»: each round is a dry post (new base) + a real post
  const AF = (w, st) => ({label: 'me', path: '/p', primary: true, status: st, before: {auto: true, window: w}, after: {auto: true, window: 300000}});
  let dry = 0; c.paintCfg = () => {}; POSTS.length = ASK.length = 0;
  POST = b => b.dry ? (dry++ ? {ok: true, files: [AF(350000, 'change')], base: {'/p': 'B'}} : {ok: true, files: [AF(450000, 'change')], base: {'/p': 'A'}})
    : b.base['/p'] === 'B' ? {ok: true, files: [AF(350000, 'written')]} : moved();
  vm.runInContext("MPERR = {}; MPDONE = {}; MPACON = true; MPACD = {'/p': {auto: true, win: '300000'}}; MPSRV = "
    + JSON.stringify({ok: true, cc_path: '/p', keys: {cc_auto_compact: {value: true}, cc_compact_window: win(450000)}}), c);
  const q = c.document.querySelector; c.document.querySelector = () => null;   // typed text comes from the draft
  await vm.runInContext('mpAcctApply()', c);
  c.document.querySelector = q; c.paintCfg = paint;
  R.acctMoved = {ask: ASK.slice(), posts: POSTS.map(b => [b.dry, b.base || null, b.accts[0].window]), err: vm.runInContext("MPERR.cc_accounts ? 1 : 0", c)};
  // only /p is edited; /w (drawn at 300000) becomes 200000 outside, while the dialog is open or before «Apply»
  Object.assign(c, {cfgSet: () => '', cfgSeg: () => '', cfgOpt: () => '', fmtTok: String});
  const untouched = async early => {
    const F = {'/p': 450000, '/w': 300000}, one = {auto: true};
    const srv = () => vm.runInContext('MPSRV = ' + JSON.stringify({ok: true, cc_path: '/p', keys: {cc_auto_compact: {value: true}, cc_compact_window: win(F['/p'])},
      cc_accts: [{label: 'w', path: '/w', auto: true, window: F['/w'], err: null}]}), c);
    vm.runInContext('MPERR = {}; MPDONE = {}; MPACON = true; MPACD = {}', c); srv(); vm.runInContext('mpCcPane()', c);
    vm.runInContext("MPACD['/p'] = {auto: true, win: '350000'}", c);
    if(early){ F['/w'] = 200000; srv(); }   // a later read, no repaint (a field has the focus)
    POSTS.length = ASK.length = 0;
    POST = b => {
      const sha = {'/p': String(F['/p']), '/w': String(F['/w'])};
      if(!b.dry && JSON.stringify(b.base) !== JSON.stringify(sha)) return moved();
      const files = b.accts.map(a => { const was = F[a.path], to = a.window == null ? was : a.window; if(!b.dry) F[a.path] = to;
        return {label: a.path, path: a.path, primary: a.path === '/p', status: to === was ? 'same' : b.dry ? 'change' : 'written',
          before: Object.assign({window: was}, one), after: Object.assign({window: to}, one)}; });
      return {ok: true, files: files, base: sha};
    };
    c.uiConfirm = async (t, o) => { const v = await ask(t, o); F['/w'] = 200000; return v; };
    c.paintCfg = () => {}; c.document.querySelector = () => null;
    await vm.runInContext('mpAcctApply()', c);
    c.uiConfirm = ask; c.document.querySelector = q; c.paintCfg = paint;
    return {file: F, ask: ASK.slice(), drafts: vm.runInContext('Object.keys(MPACD)', c)};
  };
  R.untouched = [await untouched(false), await untouched(true)];
  process.stdout.write(JSON.stringify(R));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
"""


# 3 s re-read after a Claude Code write: a revert / failed re-read note never decays to «Checking…» and follows LANG.
REREAD = "let LANG = 'en';\n" + i18n_switch(("T", "KE", "TE")) + r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const R = {}, TIMERS = [];
let IN = null, TYPED = '300000', GET = null, POST = null;
const c = {T, TE, softErr: () => {}, UIS: {getItem: () => null, setItem(){}, removeItem(){}}, esc: String, CFGCAT: 'me',
  setTimeout: f => { TIMERS.push(f); return 0; }, paintCfg: () => {}, fmtTok: String,
  cfgSet: (a, b, x) => '[' + a + '|' + x + ']', cfgSeg: (a, x) => x, cfgOpt: (a, v) => '<' + v + '>',
  document: {documentElement: {dataset: {}}, activeElement: null, addEventListener: (t, f) => { IN = f; },
    getElementById: () => ({hidden: false, contains: () => false}), querySelector: () => ({value: TYPED})},
  uiConfirm: async () => true, getJSON: async () => GET(),
  postJSON: async (u, b) => POST ? POST(u, b) : b.key === 'cc_accounts'
    ? {ok: true, files: [{label: 'me', path: '/p/settings.json', primary: true, status: b.dry ? 'change' : 'written',
       before: {auto: true, window: 450000}, after: {auto: true, window: 300000}}]}
    : {ok: true, value: b.value, files: []}};
vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(ROOT, 'web', 'js', '90b-mypref.js'), 'utf8'), c);
const keys = w => ({cc_auto_compact: {value: true, path: '/p/settings.json'}, cc_compact_window: {value: w, path: '/p/settings.json'}});
const reset = () => vm.runInContext('MPSRV = ' + JSON.stringify({ok: true, cc_path: '/p/settings.json', keys: keys(450000)})
  + "; MPERR = {}; MPDONE = {}; MPACON = null; MPACD = {}; MPANOTE = '';", c);
const fire = async () => { const f = TIMERS.shift(); await f(); };
const pane = () => vm.runInContext('mpCcPane()', c);
const reverted = async () => { reset(); TYPED = '300000'; GET = () => ({ok: true, keys: keys(450000)});
  await vm.runInContext("mpCcSet('cc_compact_window', null)", c); R.mid = R.mid || pane(); await fire(); };
(async () => {
  // a: revert, then typing in the field drops the note
  await reverted();
  R.revert = [pane(), vm.runInContext('MPDONE.cc_compact_window', c)];
  IN({target: {dataset: {mpcin: 'cc_compact_window'}, value: '3', closest: () => null}});
  R.typed = pane();
  // a: revert, then Apply with the value already stored
  await reverted(); TYPED = '450000';
  await vm.runInContext("mpCcSet('cc_compact_window', null)", c);
  R.same = pane();
  // b: the note set under en repaints in ko
  await reverted(); LANG = 'ko'; R.ko = pane(); LANG = 'en';
  // a+b: «Per account» re-read failure
  reset(); vm.runInContext("MPACON = true; MPSRV.cc_accts = [{label: 'work', path: '/w/settings.json', auto: true, window: 450000, err: null}]", c); GET = () => { throw new Error('down'); };
  await vm.runInContext('mpAcctApply()', c); await fire();
  R.acct = [vm.runInContext('MPDONE.cc_accounts', c), pane()];
  LANG = 'ko'; R.acctKo = pane(); LANG = 'en';
  vm.runInContext('delete MPERR.cc_accounts', c); R.acctGone = pane();
  // every other MPERR family: set under en, repainted under ko
  const both = () => { const e = pane(); LANG = 'ko'; const k = pane(); LANG = 'en'; return [e, k]; };
  const errOf = k => { const e = vm.runInContext('mpErrTxt(MPERR.' + k + ')', c); LANG = 'ko'; const o = vm.runInContext('mpErrTxt(MPERR.' + k + ')', c); LANG = 'en'; return [e, o]; };
  const cs = c.cfgSet; c.cfgSet = (a, b, x) => a + b + x;   // with the help text
  reset(); vm.runInContext('MPSRV.keys.cc_compact_window.value = null', c); R.unset = both(); c.cfgSet = cs;
  reset(); TYPED = '10'; await vm.runInContext("mpCcSet('cc_compact_window', null)", c); R.fCheck = both();
  reset(); TYPED = '10'; vm.runInContext("MPACON = true; MPSRV.cc_accts = [{label: '<w>', path: '/w/settings.json', auto: true, window: 450000, err: null}]", c);
  await vm.runInContext('mpAcctApply()', c); R.fAcct = errOf('cc_acct0');
  reset(); TYPED = '300000'; POST = async () => ({ok: false, err: 'weird'});
  await vm.runInContext("mpCcSet('cc_compact_window', null)", c); R.fSrv = both();
  reset(); POST = async (u, b) => ({ok: true, value: b.value, hist_err: 'symlink', files: [{label: '<w>', path: '/w/settings.json', status: 'skipped', err: 'symlink'}]});
  await vm.runInContext("mpCcSet('cc_compact_window', null)", c); TIMERS.length = 0; R.fApplied = both();
  vm.runInContext("MPSRV = {ok: true, otel: {ok: true, value: 'http://127.0.0.1:8800'}, keys: {port: {value: 8800, default: 8799, src: 'file'}}}; MPERR = {};", c);
  TYPED = '9000'; POST = async (u, b) => ({ok: true, value: b.value, otel: {ok: false, err: 'symlink'}});
  await vm.runInContext("mpSrvSet('port', false)", c); R.fOtel = errOf('port');
  c.UIS.wipe = () => {}; POST = async () => ({ok: false, err: 'weird'});
  await vm.runInContext('mpUiReset()', c); R.fReset = errOf('uireset');
  process.stdout.write(JSON.stringify(R));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ReRead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(node_e("const ROOT = %s;\n" % json.dumps(ROOT) + REREAD), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_revert_note_then_typing_not_checking(self):
        self.assertIn("Checking…", self.R["mid"])                   # before the re-read lands
        self.assertIn("Not applied — a running Claude Code wrote the file back (450000)", self.R["revert"][0])
        self.assertNotEqual(self.R["revert"][1], 2)
        self.assertNotIn("Checking…", self.R["typed"])

    def test_revert_note_then_same_value_apply_not_checking(self):
        self.assertNotIn("Checking…", self.R["same"])

    def test_unset_window_names_the_real_default(self):
        self.assertIn("Unset now, so Claude Code uses its default: 400K on a 1M model, the model window otherwise.", self.R["unset"][0])
        self.assertIn("1M 모델은 400K", self.R["unset"][1])

    def test_note_follows_language(self):
        self.assertIn("적용 안 됨 — 실행 중인 Claude Code 가 파일을 되돌렸습니다 (450000)", self.R["ko"])
        self.assertNotIn("Not applied", self.R["ko"])

    def test_per_account_reread_failure(self):
        done, p = self.R["acct"]
        self.assertNotEqual(done, 2)
        self.assertIn("Could not re-read", p)
        self.assertIn("다시 읽지 못했습니다", self.R["acctKo"])
        self.assertNotIn("Checking…", self.R["acctGone"])

    def test_every_note_family_follows_language(self):
        en, ko = self.R["fCheck"]
        self.assertIn("Check the value: min 50000", en)
        self.assertIn("값 확인: 최소 50000", ko)
        self.assertEqual(self.R["fAcct"], ["Check the value: min 50000", "값 확인: 최소 50000"])
        en, ko = self.R["fSrv"]
        self.assertIn("Save failed: weird", en)
        self.assertIn("저장 실패: weird", ko)                       # server text itself stays as sent
        en, ko = self.R["fApplied"]
        self.assertIn("Applied, but the auto-compact history was not updated: symlink · Applied, but not to: <w> (symlink)", en)
        self.assertIn("적용됐지만 자동 압축 이력은 못 남겼습니다: 심볼릭 링크 · 적용됐지만 반영 안 된 계정: <w> (심볼릭 링크)", ko)
        self.assertEqual(self.R["fOtel"], ["OTEL: symlink", "OTEL: 심볼릭 링크"])
        self.assertEqual(self.R["fReset"], ["Save failed: weird", "저장 실패: weird"])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class MyPref(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tabf = "\n".join(js_fn(f) for f in ("tabRead", "tabStores", "tabOwn"))
        r = subprocess.run(node_e("const ROOT = %s;\nconst TABF = %s;\n" % (json.dumps(ROOT), json.dumps(tabf)) + SRC),
                           capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_start_view_last_default(self):
        # R1: an empty / invalid start lands on Overview
        self.assertEqual(self.R["mv"], ["ov", "chat", "chat", "token", "br", "ov"])
        self.assertEqual(self.R["start"], ["last", "last", "retro", "last", "last"])
        self.assertEqual(self.R["mvTab"], ["struct", "chat"])

    def test_default_ignores_pipe_off(self):
        # R1: Overview has no feature flag, so pipe feature-off no longer moves the default; a saved tab still wins.
        self.assertEqual(self.R["mvOff"], ["ov", "ov", "ov", "ov", "time", "time"])

    def test_stock_order_ov_first(self):
        # R1: Overview first, then Pipelines and Timeline in the stock tab order.
        self.assertEqual(TABS[:3], ["ov", "pipe", "time"])

    def test_tabs_normalise(self):
        self.assertEqual(self.R["tabs0"], {"order": TABS, "hide": []})
        self.assertEqual(self.R["tabs1"]["order"], ["ov", "retro", "chat", "pipe", "time", "struct", "tools", "br", "token", "hist"])
        self.assertEqual(self.R["tabs1"]["hide"], ["chat"])     # 'time' dropped, unknown/dupes dropped
        self.assertEqual(self.R["tabs2"], {"order": TABS, "hide": []})

    def test_r1_old_saved_order_gets_tools_below_structure(self):
        # Prefs saved before the Tools tab keep their order and hidden tabs; Tools goes after its stock predecessor and is shown
        self.assertEqual(self.R["tabs3"], {"order": ["ov", "chat", "pipe", "time", "struct", "tools", "br", "token", "hist", "retro"], "hide": ["retro"]})

    def test_time_unhideable(self):
        self.assertEqual(self.R["hideTime"]["hide"], [])

    def test_order_move_and_stock(self):
        self.assertEqual(self.R["up"]["order"], ["ov", "time", "pipe"] + TABS[3:])
        self.assertEqual(self.R["upTop"]["order"], TABS)
        self.assertEqual(self.R["allHidden"]["hide"], [])
        self.assertEqual(self.R["stock"], [True, False])

    def test_parse_by_default_type(self):
        p = self.R["parse"]
        self.assertEqual(p[0], [True, 300])
        self.assertFalse(p[1])
        self.assertEqual(p[2], [True, [["2026-09-01", 5]]])
        self.assertFalse(p[3])
        self.assertEqual(p[4], [True, "me"])

    def test_check_matches_server_bounds(self):
        c = self.R["check"]
        # one rule for numbers: out of range is refused with the bound, never clamped
        self.assertEqual(c[0], [False, "최소 1024"])
        self.assertEqual(c[1], [False, "최대 65535"])
        self.assertEqual(c[2], [True, 8801])
        self.assertFalse(c[3])
        self.assertEqual(c[4], [True, 8800])
        self.assertEqual(c[5:8], [False, False, False])
        self.assertEqual(c[8], [True, "cart"])
        self.assertEqual(c[9:11], [False, False])
        self.assertEqual(c[11], [True, "~/.claude/hooks"])
        self.assertEqual(c[12], [True, []])
        self.assertFalse(c[13])                                    # blank after trim
        self.assertEqual(c[14], [True, "me"])                      # preview shows the trimmed text
        self.assertEqual(c[15:17], [False, False])                 # "~foo" and >512 chars, like prefs._v_dir
        self.assertEqual(c[17], [True, "~"])
        self.assertEqual(c[18], [False, "최대 65535"])
        self.assertEqual(c[19], [False, "최소 50000"])
        self.assertEqual(c[20], [True, 450000])

    def test_cc_pane_other_accounts(self):
        p = self.R["ccPane"]
        self.assertEqual(p[0], p[1])                     # no / empty cc_accts: same markup as before
        self.assertNotIn("<off*>", p[0])                 # no extras: no «Per account» switch
        self.assertIn("<off*><on>", p[2])                # same values: switch starts off, single-value rows stay
        self.assertIn("cc_compact_window:set", p[2])
        self.assertNotIn("work:", p[2])
        self.assertIn("<off*>", p[4])                    # an err row does not count as a difference
        self.assertIn("&lt;x>: 심볼릭 링크", p[4])   # label escaped, known server reason translated (TE)
        self.assertIn("<div class=cfgpd>work: autoCompactWindow 300000</div>", self.R["ccOff"])

    def test_per_account_starts_on_when_different(self):
        p = self.R["ccPane"][3]
        self.assertIn("<off><on*>", p)
        self.assertIn("<go>", p)                         # «Apply to changed accounts»
        self.assertNotIn("cc_compact_window:set", p)     # single-value rows replaced
        self.assertIn('data-mpacct=0', p)
        self.assertIn('data-mpacct=1 type=number', p)
        self.assertIn('value="300000"', p)               # prefilled from the account's own value
        self.assertIn("[work|/w/settings.json|", p)

    def test_per_account_preview_only_changed(self):
        m = self.R["prev"]
        self.assertIn("work /w/settings.json\ntrue,450000 → true,300000", m)
        self.assertNotIn("me /p/settings.json", m)        # "same" rows are not listed
        self.assertIn("gone /g/settings.json\n건너뜀: 심볼릭 링크", m)
        self.assertEqual(self.R["prevPosts"], [["cc_accounts", True, 3]])   # confirm stub cancels: no real POST

    def test_per_account_none_changed(self):
        conf, posts, note, pane = self.R["none"]
        self.assertIsNone(conf)
        self.assertEqual(posts, 1)                        # dry only
        self.assertIn("바뀐 계정이 없습니다", note)
        self.assertIn("건너뜀: 심볼릭 링크", note)
        self.assertIn("바뀐 계정이 없습니다", pane)
        self.assertEqual(self.R["badWin"][0], 0)          # client check refuses before any POST
        self.assertIn("50000", self.R["badWin"][1])

    def test_cc_confirm_lists_every_file(self):
        m = self.R["ccConf"]
        self.assertLess(m.index("/p/settings.json\ntrue\n→ false"), m.index("/w/settings.json\ntrue\n→ false"))
        self.assertIn("/b/settings.json\n건너뜀: settings.json 이 없습니다", m)
        self.assertNotIn("/w/settings.json", self.R["ccConfSame"])   # already at the new value: not listed

    def test_per_account_auto_only_when_changed(self):
        self.assertEqual(self.R["prevAuto"], [None, None, None])      # untouched auto is not sent (file key stays absent)
        self.assertEqual(self.R["autoSent"], [None, False, None])

    def test_main_account_select(self):
        self.assertEqual(self.R["maNone"], "")                      # <2 accounts: no row
        self.assertIn("mpma{=", self.R["maRow"])
        self.assertIn(",work=work,", self.R["maRow"])
        self.assertIn("&lt;x>", self.R["maRow"])                   # label escaped (cfgSel esc), never through T()
        self.assertNotIn("me=me", self.R["maRow"])                 # primary is the default option only
        self.assertIn("mpma{=", self.R["maSel"])
        self.assertIn("work=work*", self.R["maSel"])
        self.assertEqual([self.R["maPrim"], self.R["maGone"]], ["", ""])

    def test_main_account_act(self):
        self.assertEqual(self.R["maPut"], "work")
        self.assertIsNone(self.R["maClr"])
        self.assertEqual(self.R["maRd"], 2)                        # repaint after each change

    def test_only_main_row_removed(self):
        self.assertNotIn("mpom", self.R["omRow"])
        self.assertFalse(self.R["omAct"])

    def test_server_error_korean(self):
        self.assertEqual(self.R["srvErr"], ["저장 실패: 1024~65535 사이 정수를 적으세요", "저장 실패: weird"])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SrvConfirm(unittest.TestCase):
    def test_server_setting_confirm_branches(self):
        r = subprocess.run(node_e("const ROOT = %s;\n" % json.dumps(ROOT) + SRV), capture_output=True, text=True, timeout=20, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        R = json.loads(r.stdout)
        self.assertEqual(R["pending"], [1, 0, 0, "Change", True])   # dialog open: no POST, no repaint yet
        self.assertEqual(R["cancel"], [0, 1, False, 0])              # Cancel/Esc: draft dropped, repainted once, nothing posted
        self.assertEqual(R["ok"], [1, [["/api/prefs/set", "port", 9000]], 1])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class DraftAndReread(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(node_e("const ROOT = %s;\n" % json.dumps(ROOT) + DRAFT), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_failed_save_keeps_the_typed_text(self):
        f = self.R["fail"]
        self.assertEqual((len(f["ask"]), f["posts"][0]["value"]), (1, 9000))
        self.assertEqual((f["draft"], f["input"]), ("9000", "9000"))
        self.assertEqual(f["err"], "Save failed: check the server")   # not the browser's «Failed to fetch»

    def test_failed_reset_stores_no_draft(self):
        self.assertEqual((len(self.R["reset"]["posts"]), self.R["reset"]["draft"]), (1, None))

    def test_compaction_apply_compares_with_the_file_now(self):
        o = self.R["outside"]
        self.assertEqual(len(o["ask"]), 1)
        self.assertIn("300000\n→ 450000", o["ask"][0])
        self.assertEqual([p["value"] for p in o["posts"]], [450000])
        self.assertEqual((self.R["already"]["ask"], self.R["already"]["posts"]), ([], []))

    def test_compaction_apply_goes_on_when_the_reread_fails(self):
        n = self.R["noread"]
        self.assertIn("450000\n→ 300000", n["ask"][0])
        self.assertEqual([p["value"] for p in n["posts"]], [300000])

    def test_changed_reply_opens_a_new_preview(self):
        line = "The file changed since the preview. Preview again."
        m = self.R["moved"]
        self.assertEqual([p["base"] for p in m["posts"]], [{"/p": "A"}, {"/p": "B"}])
        self.assertEqual(len(m["ask"]), 2)
        self.assertNotIn(line, m["ask"][0])
        self.assertEqual(m["ask"][1].splitlines()[0], line)
        self.assertIn("350000\n→ 300000", m["ask"][1])               # the second preview shows the file as it is now
        self.assertEqual((self.R["typedUnder"][1], m["err"], m["draft"]), ("300000", "", None))
        s = self.R["movedSame"]
        self.assertEqual((len(s["ask"]), len(s["posts"]), s["draft"], s["err"]), (1, 1, None, ""))
        n = self.R["movedNoread"]
        self.assertEqual((len(n["ask"]), len(n["posts"]), n["draft"]), (1, 1, "300000"))
        self.assertIn("file changed since the preview", n["err"])
        a = self.R["acctMoved"]
        self.assertEqual(a["posts"], [[True, None, 300000], [False, {"/p": "A"}, 300000], [True, None, 300000], [False, {"/p": "B"}, 300000]])
        self.assertEqual((len(a["ask"]), a["ask"][1].splitlines()[0], a["err"]), (2, line, 0))

    def test_untouched_account_keeps_its_outside_change(self):
        for u, dialogs in zip(self.R["untouched"], (2, 1)):
            self.assertEqual((u["file"], len(u["ask"]), u["drafts"]), ({"/p": 350000, "/w": 200000}, dialogs, []))
            self.assertFalse([a for a in u["ask"] if "/w" in a])

    def test_base_is_taken_before_the_dialog(self):
        self.assertEqual([p["base"] for p in self.R["replaced"]["posts"]], [{"/p": "A"}])
        self.assertEqual([p["base"] for p in self.R["cachedBase"]], [{"/p": "C"}])

    def test_no_raw_browser_error_text_in_settings(self):
        for f in ("90b-mypref", "90c-features", "90d-mailwatch", "90e-diag", "90f-hookconn"):
            with open(os.path.join(ROOT, "web", "js", f + ".js"), encoding="utf-8") as fh:
                s = fh.read()
            with self.subTest(file=f):
                self.assertNotRegex(s, r"\(e && e\.message\) \|\| e")
                self.assertIn("fetchErrMsg(e)", s)


if __name__ == "__main__":
    unittest.main()
