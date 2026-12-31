"""«Overview» «Changes» layer (49d-overview-changes.js · 63b-overview-changes.css · 08 morphKids data-mkeep): R1-R4.
Node harness (tests.test_overview_code_js H2 + FAKE_DOM); getJSON and the 88e paint are stubbed — no live files, clock or network."""
import os
import re
import shutil
import unittest

from tests._load import ROOT, js_fn
from tests.test_overview_code_js import DOT, H2
from tests.test_overview_js import FAKE_DOM, js, sess
from tests.test_pl_now_js import _const, run


def _src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


SRC = _src("web", "js", "49d-overview-changes.js")
CODE = re.sub(r"(?m)^\s*//.*$|\s//\s.*$", "", SRC)   # comments name the forbidden classes on purpose
CSS = _src("web", "css", "63-overview.css")
CSS_B = _src("web", "css", "63b-overview-changes.css")
BASE = ("const NL = String.fromCharCode(10);\n" + "\n".join(js_fn(n) for n in ("splitDiff", "dfHdrPath", "gitUnq")) + "\n" + r"""
let PEND = [], GETS = [], RVN = [];
function getJSON(u){ GETS.push(u); return new Promise((res, rej) => PEND.push({u, res, rej})); }
function reply(pfx, v){ const i = PEND.findIndex(p => p.u.indexOf(pfx) === 0); if(i < 0) throw new Error('no request ' + pfx); const p = PEND.splice(i, 1)[0]; if(v === 'fail') p.rej(new Error('x')); else p.res(v); }
const tick = () => new Promise(r => setTimeout(r, 0));
// R1: shared icon builder stubs (07-file-icons.js)
function fileIco(n){ return '<i class=ftic></i>'; }
function folderIco(l, o){ return '<i class="ftic ftdir' + (o ? ' ftdir-open' : '') + '"></i>'; }
function rvnPaint(el){ RVN.push(['paint', el && el._a ? el._a.id : '']); }
function rvnLoad(s){ return [{id: 'a'}, {id: 'b'}]; }
function rvOpen(c, s){ CALLS.push(['rvOpen', c, s]); }
function loadDiff(){ CALLS.push(['loadDiff'].concat(Array.from(arguments))); }
function dragTrack(){}
function lsDel(k){ delete LS[k]; }
let FOCUS = [];
const El0 = El;
El = function(tag, a){ const e = El0(tag, a); e.querySelector = s => find(e, s.replace(/^.*\./, '')); e._ls = {}; e.addEventListener = (t, f) => { e._ls[t] = f; };
  e.style = {setProperty(k, v){ e.style[k] = v; }, removeProperty(k){ delete e.style[k]; }}; e.focus = () => FOCUS.push(e._a['class'] || e.nodeName); e.isConnected = true; return e; };
FEED = El('main');
FEED.innerHTML = '<div class=ovw><div class=ovkr><div class=ovk></div></div><div class=ovg><section class=ovses></section><section class=ovgr><b class=ovh id=ovth tabindex=-1>Changes</b></section></div>'
  + '<section class=ovcp id=ovcp data-mkeep hidden></section></div>';
document.querySelector = q => /#ovth/.test(q) ? findBy('id', 'ovth') : /\.ovcp\b/.test(q) ? find(FEED, 'ovcp') : null;
document.querySelectorAll = q => { const o = []; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1 && /\btlgri\b/.test(c._a['class'] || '') && 'data-tlgrf' in c._a) o.push(c); w(c); } })(FEED); return o; };
var mainView = 'ov';
FHL = {ok: true, last_sid: {s01: 1, s02: 2, 'sess-0001': 1}};   // R2 auto-pick needs file-history edits; tests override it
ovPaint = function(){ ovcpSync(ovLive(SESS)); ovcpTick(Date.now()); ovcpPaint(FEED); };
const esc_ = k => ({key: k, defaultPrevented: false, isComposing: false, preventDefault(){ this.defaultPrevented = true; }});
const pane = () => find(FEED, 'ovcp');
const part = c => find(pane(), c);
const txt = c => { const p = part(c); return p ? p.textContent : null; };
const rowsOf = () => { const l = part('ovcpl'), out = []; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1 && /\bovcpi\b/.test(c._a['class'] || '')) out.push([c._a['data-ovcpp'], c._a['class'], c.textContent]); w(c); } })(l); return out; };
const hit = n => ({hasAttribute: k => k in n._a, getAttribute: k => k in n._a ? n._a[k] : null, dataset: {ovcwd: n._a['data-ovcwd'], ovsid: n._a['data-ovsid']}});
const clickOn = n => ovClick({target: {closest: q => hit(n)}});
const findBy = (attr, val) => { let r = null; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1 && c._a[attr] === val && !r) r = c; w(c); } })(FEED); return r; };
""")
# Stub renderers + 88e hooks (most tests): body markup carries the rvp path so R4 can see what reached the renderer.
FAKE_R = r"""
let RVE = false;
function diffHtml(src, lang, rvp){ return '<table class="sbs uni" data-rvp="' + esc(rvp) + '"><tr><td>' + esc(src) + '</td></tr></table>'; }
function sbsHtml(src, lang, rvp){ return '<table class=sbs data-rvp="' + esc(rvp) + '"><tr><td>' + esc(src) + '</td></tr></table>'; }
const agLang = p => 'py';
function rvnEditing(){ return RVE; }
function rvnPaneSet(s, r){ RVN.push(['set', s, r]); }
function rvnPaneDrop(){ RVE = false; RVN.push(['drop']); }
"""
# Shipped 30-diff renderers + 88e gutter (R4): a pane body row must carry the «+» gutter for its path, as in the popup.
REAL_R = ("const agLang = p => 'none';\nconst RVN_SID = '';\nlet RVN_PANE = {sid: '', repo: ''}, RVN_ED = null;\n" + _const("proseCls", "30-diff.js") + "\n"
          + "\n".join(js_fn(n) for n in ("diffHtml", "sbsHtml", "sbsRows", "inlineMark", "dhl", "rvnGut", "rvnAttr", "rvnSid", "rvnPaneSet", "rvnPaneDrop", "rvnEditing")) + "\n")
LIST = {"ok": True, "partial": False, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [
    {"rel": "src/a.py", "st": "M", "add": 3, "del": 1, "t": 900},
    {"rel": "lib/same.py", "st": "M", "add": 0, "del": 0, "same": True, "t": 950},
    {"rel": "new.txt", "st": "A", "add": 2, "del": 0, "untr": True, "t": 800}]}]}


IX = {"ok": True, "partial": False, "projects": [{"root": "/w/app", "proj": "app", "t": 900, "n": 3, "sessions": [
    {"sid": "s01", "t": 900, "n": 3, "top": "a.py"}, {"sid": "s02", "t": 800, "n": 1, "top": "b.py"}, {"sid": "sess-0001", "t": 700, "n": 3, "top": "a.py"}]}]}


def h(pre, body, ls="", real=False):
    """Harness: H2 + stubs, optional LS presets before 49d loads, a loaded index (IX, no refetch; tests override OVCP.ix), then an async body that fills OUT."""
    return run(H2 + FAKE_DOM + DOT + BASE + (REAL_R if real else FAKE_R) + ls + "\n" + SRC + "\nOVCP.ix = " + js(IX) + "; OVCP.ixAt = 1e15;\n" + pre
               + "\n(async () => { const OUT = []; " + body + " console.log(JSON.stringify(OUT)); })().catch(e => { console.error(e.stack); process.exit(1); });")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewChanges(unittest.TestCase):
    # R4/R5 ───────────────────────────────────────────────────────────────────
    def test_r5_head_opens_work_log_changes_chip_opens_layer(self):
        out = h("SESS = " + js([sess(1, branch="dev", cwd="/w/app"), sess(2, cwd="/w/b")]) + ";",
                "FEED.innerHTML = '<div class=ovw><div class=ovg>' + ovSessHtml(ovLive(SESS), true) + '</div><section class=ovcp data-mkeep hidden></section></div>';"
                " OVCP.sid = ''; GETS = []; CALLS = [];"
                " clickOn(findBy('data-ovsid', 's02')); OUT.push(OVCP.open, CALLS.slice(), GETS.slice());"          # card head/body: work-log popup only
                " CALLS = []; clickOn(findBy('data-ovchg', '')); OUT.push(OVCP.open && FOCUS.indexOf('ovcp') >= 0, OVCP.sid, OVCP.pin, OVCP.ctx, CALLS.slice(), GETS.slice());"
                " reply('/api/session/changes', " + js(LIST) + "); await tick();"
                " OUT.push(rowsOf()); reply('/api/git/diff', {ok: true, diff: 'diff --git a/src/a.py b/src/a.py' + NL + '@@ -1 +1 @@' + NL + '-x' + NL + '+y'}); await tick();"
                " OUT.push(txt('ovcpb').indexOf('+y') >= 0, OVCP.body.html.indexOf('class=\"sbs uni\" data-rvp=\"src/a.py\"') >= 0, CALLS);")
        open0, calls0, gets0, opened, sid, pin, ctx, calls, gets, rows, has_y, uni, calls2 = out
        self.assertEqual((open0, calls0, gets0), (False, [["sessOpenRow", "/w/b", "s02"]], []))
        self.assertTrue(opened)                                                        # «Changes» opened it, focus moved into it
        self.assertEqual((sid, pin, ctx), ("s01", True, "/w/app"))                     # shown under its project
        self.assertEqual(calls, [])                                                    # no sessOpenRow, loadDiff or popup
        self.assertEqual(gets, ["/api/session/changes?sid=s01"])
        self.assertEqual(rows[0][0], "src/a.py")
        self.assertIn("+3 −1", rows[0][2])                                         # +a −d on each changed row
        self.assertTrue(has_y and uni)                                                 # body = diffHtml (unified default) in place
        self.assertEqual(calls2, [])

    def test_r5_one_action_per_card_control(self):
        card = ("const CARD = {querySelector: s => s === '.ovsh' ? {dataset: {ovcwd: '/w/app', ovsid: 's01'}} : null};"
                " const T5 = (attrs, ds) => ({hasAttribute: k => k in attrs, getAttribute: k => k in attrs ? attrs[k] : null, dataset: ds || {}, closest: q => CARD, nodeType: 1});")
        out = h("SESS = " + js([sess(1, cwd="/w/app")]) + "; OVCP.ix = " + js({"ok": True, "projects": [
                    {"root": "/w/app", "proj": "app", "t": 9, "n": 1, "sessions": [{"sid": "s01", "t": 9, "n": 2}]},
                    {"root": "/w/lib", "proj": "lib", "t": 8, "n": 1, "sessions": [{"sid": "s01", "t": 8, "n": 2}]}]}) + ";" + card,
                "const go = t => { CALLS = []; ovClick({target: {closest: q => t}}); return [CALLS.slice(), OVCP.open, OVCP.sid, OVCP.ctx, OVCP.pref]; };"
                " OUT.push(go(T5({'data-ovcwd': '/w/app', 'data-ovsid': 's01'}, {ovcwd: '/w/app', ovsid: 's01'})));"   # head / body
                " OUT.push(go(T5({'data-term': 's01'}, {term: 's01'})));"                                             # «Terminal»: 88d only
                " OUT.push(go(T5({'data-ovdiff': '/w/lib'}, {ovdiff: '/w/lib'})));"                                   # «Repos» chip
                " reply('/api/session/changes?sid=s01', {ok: true, repos: [{root: '/w/app', proj: 'app', base: '', kind: 'head', files: [{rel: 'a.py', add: 1, del: 0}]},"
                " {root: '/w/lib', proj: 'lib', base: '', kind: 'head', files: [{rel: 'l.py', add: 1, del: 0}]}]}); await tick(); OUT.push(OVCP.pick);"
                " ovcpClose(false); OUT.push(go(T5({'data-ovchg': '', 'data-ovcwd': '/w/app', 'data-ovsid': 's01'}, {ovcwd: '/w/app', ovsid: 's01'})));"
                " OUT.push(go(T5({'data-pnagc': 'a1', 'data-pntid': 't1'}, {pnagc: 'a1', pntid: 't1'})));")
        head, term, chip, pick, chg, sub = out
        self.assertEqual(head, [[["sessOpenRow", "/w/app", "s01"]], False, "", "", ""])
        self.assertEqual(term[:2], [[], False])
        self.assertEqual(chip[:2], [[], True])
        self.assertEqual(chip[2:], ["s01", "/w/lib", "/w/lib"])                        # that repo's project, its files picked first
        self.assertEqual(pick, {"root": "/w/lib", "rel": "l.py"})
        self.assertEqual(chg[:4], [[], True, "s01", "/w/app"])                         # «Changes»: newest project of that session
        self.assertEqual(sub[0], [["openAgent"]])
        self.assertNotIn("loadDiff", repr(out))                                        # no diff popup from the card

    def test_r4_changes_button_opens_layer_focus_returns(self):
        out = h("SESS = " + js([sess(1, branch="dev", cwd="/w/app")]) + ";",
                "const btn = El('button', {class: 'ovdf'}); const b = {hasAttribute: k => k === 'data-ovchg' || k === 'data-ovcwd' || k === 'data-ovsid', getAttribute: () => null, dataset: {ovcwd: '/w/app', ovsid: 's01'}, nodeType: 1};"
                " ovcpSelect('s01', true, btn); OUT.push(OVCP.sid, OVCP.open, OVCP.ret === btn, CALLS, Object.keys(LS).filter(k => k.indexOf('fold') >= 0));"
                " FOCUS = []; ovcpDocKey(esc_('Escape')); OUT.push(OVCP.open, FOCUS.slice());"
                " ovClick({target: {closest: q => b}}); OUT.push(OVCP.open);")
        self.assertEqual(out, ["s01", True, True, [], [], False, ["ovdf"], True])       # no fold pref · Esc returns focus to the clicked button

    def test_r2_opens_only_on_click_and_closes(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "const ob = El('button', {class: 'ovdf'});"
                " ovPaint(); ovPaint(); OUT.push(OVCP.sid, OVCP.open, GETS.slice());"                       # auto-pick never opens or fetches
                " ovcpSelect(OVCP.sid, true, ob); OUT.push(OVCP.open, GETS.slice()); reply('/api/session/changes', " + js(LIST) + "); await tick();"
                " for(let i = 0; i < 3; i++) ovPaint(); OUT.push(OVCP.open, rowsOf().length);"              # polls keep it open and filled
                " const pre = esc_('Escape'); pre.defaultPrevented = true; ovcpDocKey(pre); OUT.push(OVCP.open);"   # 88e editor / popover Esc came first
                " const inside = {closest: q => ({}), isConnected: true}; ovcpDocClick({target: inside}); OUT.push(OVCP.open);"
                " ovcpDocClick({target: {closest: q => null, isConnected: false}}); OUT.push(OVCP.open);"   # a node a repaint replaced
                " FOCUS = []; ovcpDocClick({target: {closest: q => null, isConnected: true}}); OUT.push(OVCP.open, FOCUS.slice());"
                " ovcpSelect(OVCP.sid, true, ob); clickOn(findBy('data-ovcpa', 'close')); OUT.push(OVCP.open, FOCUS.slice());"
                " ovcpOpen(); ovcpDocKey(esc_('Enter')); OUT.push(OVCP.open);")
        self.assertEqual(out[:3], ["s01", False, []])
        self.assertEqual(out[3:5], [True, ["/api/session/changes?sid=s01"]])
        self.assertEqual(out[5:7], [True, 3])
        self.assertEqual(out[7:10], [True, True, True])
        self.assertEqual(out[10:12], [False, []])                                       # outside click closes, focus left where the person clicked
        self.assertEqual(out[12:14], [False, ["ovcp", "ovdf"]])                        # «Close» returns focus to what opened it
        self.assertTrue(out[14])

    def test_r5_no_kpi_opener_host_markup(self):
        two = {"ok": True, "projects": [dict(IX["projects"][0]), dict(IX["projects"][0], root="/w/lib", proj="lib")]}
        out = h("SESS = " + js([sess(1, state="ask", project="p01")]) + ";",
                "OUT.push(typeof ovcpOpenerHtml); OVCP.ix = " + js(two) + "; ovPaint(); OUT.push(ovHtml()); OVCP.open = true; OUT.push(ovHtml());")
        kind, closed, opened = out
        self.assertEqual(kind, "undefined")                                            # R5: the KPI-row opener is gone (the 49e box replaces it)
        self.assertNotRegex(closed, r"ovcpo|data-ovcpa=open")
        self.assertRegex(closed, r"^<div class=ovw><div class=ovkr><div class=ovk .*?</div></div>")   # the KPI row holds the strip only
        self.assertRegex(closed, r"</div><section class=\"ovcp\" id=ovcp data-mkeep [^>]* hidden></section></div>$")   # last child of .ovw, outside the grid
        self.assertEqual(closed.count('class="ovcp'), 1)                               # one host, none inside the card grid
        self.assertIn('<section class="ovcp on" id=ovcp data-mkeep', opened)
        self.assertNotIn(" hidden>", opened)

    def test_r5_keep_list_css_and_opener_gone(self):
        self.assertNotIn("ovcpOpenerHtml", SRC)
        self.assertNotRegex(CODE, r"ovcpo\b|'open'")                                    # no opener markup or «open» action left
        keep = re.search(r"const OVCP_KEEP = '([^']*)'", SRC).group(1)
        self.assertIn(".ovw .ovgr", keep)                                              # a «Changes» box click never closes the layer it opens
        self.assertNotIn(".ovtr", keep)
        self.assertNotIn("ovcpo", keep)
        bare = re.sub(r"/\*.*?\*/", "", CSS_B, flags=re.S)
        self.assertNotRegex(bare, r"\.ovcpoc?\b")
        self.assertIn(".ovkr{display:flex;", bare)                                      # the KPI row rule stays

    def test_r4_cur_keeps_pick_while_list_loads(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "ovcpSel('s01', '', '/w/app', true); OVCP.pick = {root: '/w/app', rel: 'new.txt'}; OVCP.open = true; ovcpPaint(FEED); OUT.push(OVCP.pick, ovcpCur());"
                " OVCP.d = {ok: false}; OUT.push(ovcpCur(), OVCP.pick); OVCP.d = null; ovcpTick(1); reply('/api/session/changes?sid=s01', " + js(LIST) + "); await tick();"
                " OUT.push(OVCP.pick, GETS.filter(u => u.indexOf('/api/git/diff') === 0));")
        pick0, cur0, cur1, pick1, pick2, diffs = out
        self.assertEqual((pick0, cur0, cur1, pick1), ({"root": "/w/app", "rel": "new.txt"}, None, None, {"root": "/w/app", "rel": "new.txt"}))   # no list: pick untouched
        self.assertEqual(pick2, {"root": "/w/app", "rel": "new.txt"})                  # the list landed: the requested file, not the auto one
        self.assertEqual(diffs, ["/api/git/diff?cwd=%2Fw%2Fapp&scope=b:abc1234&path=new.txt&new=new.txt"])

    def test_r4_close_focus_falls_back_to_tree_heading(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "const b = El('button', {class: 'ovdf'}); ovcpSelect('s01', true, b); b.isConnected = false; FOCUS = []; ovcpDocKey(esc_('Escape')); OUT.push(FOCUS.slice());")
        self.assertEqual(out, [["ovh"]])                                               # opener replaced, no tree key: the «Changes» heading

    def test_r2_mkeep_host_keeps_children_across_morph(self):
        out = h("", "const old = El('root'); old.innerHTML = '<div class=ovg><section class=ovses>a</section></div><section class=ovcp data-mkeep hidden><div class=ovcph>KEPT</div></section>';"
                " const nw = El('root'); nw.innerHTML = '<div class=ovg><section class=ovses>b</section></div><section class=\"ovcp on\" data-mkeep aria-label=x></section>';"
                " morphKids(old, nw); const host = find(old, 'ovcp'); OUT.push(host.textContent, host._a['aria-label'], host._a['class'], 'hidden' in host._a, find(old, 'ovses').textContent);"
                " const o2 = El('root'); o2.innerHTML = '<section class=ovcp><div>X</div></section>'; const n2 = El('root'); n2.innerHTML = '<section class=ovcp></section>';"
                " morphKids(o2, n2); OUT.push(o2.textContent);")
        self.assertEqual(out, ["KEPT", "x", "ovcp on", False, "b", ""])                  # open state synced from markup; without data-mkeep a poll empties it

    def test_r1_stale_list_and_body_replies_dropped(self):
        out = h("SESS = " + js([sess(1, state="ask"), sess(2)]) + ";",
                "OVCP.open = true; ovPaint(); ovcpSelect('s02', true);"
                " reply('/api/session/changes?sid=s01', " + js(LIST) + "); await tick(); OUT.push(OVCP.sid, OVCP.d);"
                " reply('/api/session/changes?sid=s02', " + js(LIST) + "); await tick(); OUT.push(!!OVCP.d);"
                " clickOn(findBy('data-ovcpp', 'new.txt'));"
                " reply('/api/git/diff?cwd=%2Fw%2Fapp&scope=b:abc1234&path=src', {ok: true, diff: '@@ -1 +1 @@' + NL + '+late'}); await tick();"
                " OUT.push(OVCP.raw, txt('ovcpb'));")
        self.assertEqual(out[:3], ["s02", None, True])
        self.assertIsNone(out[3])                                                       # late body for the old pick dropped
        self.assertEqual(out[4], "Loading…")

    # R2 ──────────────────────────────────────────────────────────────────────
    def test_r2_pick_order(self):
        live = [sess(1, state="wait"), sess(2, state="ask"), sess(3, state="wait"), sess(4, state="tool")]
        out = h("", "const L = " + js(live) + ";"
                " OUT.push(ovcpPick(L, [{sid: 'gone'}, {sid: 's03'}, {sid: 's01'}], {s01: 1, s03: 2, s04: 9}));"   # first live attention row with edits
                " OUT.push(ovcpPick(L, [{sid: 's03'}], {s01: 1, s04: 9}));"                  # attention row without edits skipped
                " OUT.push(ovcpPick(L, [], {s02: 1, s04: 9}));"                              # then a live «Needs you» card with edits
                " OUT.push(ovcpPick(L, [], {s01: 5, s04: 9, old: 99}));"                     # needs-you s02 has no edits: newest live edit
                " OUT.push(ovcpPick([L[0]], [], {old1: 50, old2: 70}));"                     # then the newest ended sid
                " OUT.push(ovcpPick(L, [{sid: 's02'}], {}), ovcpPick([], [], null));")       # nothing edited: empty-state line
        self.assertEqual(out, ["s03", "s04", "s02", "s04", "old2", "", ""])

    def test_r2_auto_select_and_empty_states(self):
        out = h("SESS = " + js([sess(1, state="wait", cwd="/w/app"), sess(2, state="ask", cwd="/w/b")]) + ";",
                "ovPaint(); OUT.push(OVCP.sid, OVCP.pin, GETS.slice()); ovcpOpen(); OUT.push(GETS.slice());"
                " reply('/api/session/changes', {ok: true, repos: [{root: '/w/b', proj: 'b', base: 'abc1234', kind: 'start', files: []}]}); await tick();"
                " OUT.push(txt('ovcpb'));")
        sid, pin, closed, gets, body = out
        self.assertEqual((sid, pin), ("s02", False))                                    # needs-you card, without a click
        self.assertEqual(closed, [])                                                    # the pick alone fetches nothing (layer closed)
        self.assertEqual(gets, ["/api/session/changes?sid=s02"])
        self.assertEqual(body, "No changed files since session start")
        wait = h("SESS = " + js([sess(1, state="ask")]) + "; ATTN = null;", "ovPaint(); OUT.push(OVCP.sid, GETS.slice()); ATTN = {rows: []}; ovPaint(); OUT.push(OVCP.sid);")
        self.assertEqual(wait, ["", [], "s01"])                                        # attention not loaded yet = unknown: no pick
        none = h("SESS = []; FHL = null; OVCP.ix = {ok: true, projects: []};", "ovcpOpen(); OUT.push(OVCP.sid, txt('ovcpb'), GETS);"
                 " OVCP.ix = null; ovcpPaint(FEED); OUT.push(txt('ovcpb')); OVCP.ix = {ok: false}; ovcpPaint(FEED); OUT.push(txt('ovcpb'));")
        self.assertEqual(none, ["", "No session has changed files yet", [], "Loading…", "Could not load"])   # unknown index is never «none»
        bad = h("SESS = " + js([sess(1, state="ask")]) + ";", "ovPaint(); ovcpOpen(); reply('/api/session/changes', 'fail'); await tick(); OUT.push(txt('ovcpb'));")
        self.assertEqual(bad, ["Could not load"])                                       # unknown (incl. 404), never «no files»
        cx = h("SESS = " + js([sess(1, state="ask", plat="cx")]) + ";", "ovPaint(); ovcpOpen(); OUT.push(txt('ovcpb'), GETS);")
        self.assertEqual(cx, ["File history does not record this CLI", []])
        part_ = h("SESS = " + js([sess(1, state="ask")]) + ";", "ovPaint(); ovcpOpen(); reply('/api/session/changes', " + js(dict(LIST, partial=True)) + "); await tick(); OUT.push(txt('ovcpl'));")
        self.assertIn("Edit history is still being read", part_[0])

    def test_r2_secret_file_never_auto_picked(self):
        d = {"ok": True, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [
            {"rel": ".env.local", "add": 1, "del": 0, "sec": True}, {"rel": "b.py", "add": 1, "del": 1}]}]}
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(d) + "); await tick(); OUT.push(OVCP.pick, GETS.filter(u => u.indexOf('/api/git/diff') === 0));"
                " OVCP.d.repos[0].files.pop(); OVCP.pick = null; ovcpPaint(FEED); OUT.push(OVCP.pick, txt('ovcpb'));")
        self.assertEqual(out[0], {"root": "/w/app", "rel": "b.py"})
        self.assertNotIn(".env", "".join(out[1]))
        self.assertEqual(out[2:], [None, "Select a file to show its diff"])

    def test_r2_tree_projects_sessions_files_labels(self):
        ix = {"ok": True, "projects": [
            {"root": "/w/lib", "proj": "lib", "t": 200, "n": 4, "sessions": [{"sid": "old-ended-1", "t": 200, "n": 4, "top": "x.py"}]},
            {"root": "/w/shop", "proj": "shop", "t": 100, "n": 3, "sessions": [
                {"sid": "old-ended-2", "t": 150, "n": 1, "top": "z.py"}, {"sid": "s02", "t": 50, "n": 1, "top": "a.py"},
                {"sid": "s01", "t": 100, "n": 2, "top": "cart.py", "todo": "Fix the <b>cart</b> total"}]}]}
        out = h("SESS = " + js([sess(1, state="ask", project="p01"), sess(2)]) + "; FHL = {ok: true, last_sid: {s01: 100}}; OVCP.ix = " + js(ix) + ";"
                " function hhmm(t){ return 'T' + t; }",
                "OVCP.open = true; ovPaint(); const L = part('ovcpl');"
                " const walk = (n, o) => { for(const c of n.childNodes || []){ if(c.nodeType === 1){ const k = c._a['class'] || '';"
                " if(/\\bovcpj\\b/.test(k)) o.push(['P', c._a['data-ovcpj'], c.textContent]); if(/\\bovcps\\b/.test(k)) o.push(['S', c._a['data-ovcps'], c._a.title, c.textContent, /\\bon\\b/.test(k)]);"
                " if(/\\bovcpi\\b/.test(k)) o.push(['F', c._a['data-ovcpp']]); walk(c, o); } } return o; };"
                " reply('/api/session/changes?sid=s01', " + js(LIST) + "); await tick(); OUT.push(walk(L, []), L._sh);"
                " clickOn(findBy('data-ovcpj', '/w/lib')); clickOn(findBy('data-ovcpa', 'ended')); clickOn(findBy('data-ovcps', 'old-ended-1')); OUT.push(OVCP.sid, OVCP.ctx, OVCP.open, GETS.slice(-1)[0], walk(L, []));"
                " SESS = []; ovPaint(); OUT.push(OVCP.sid);")
        tree, raw, sid, ctx, open_, url, tree2, kept = out
        P = [r for r in tree if r[0] == "P"]
        self.assertEqual(P, [["P", "/w/lib", "lib1 session · 4 files"], ["P", "/w/shop", "shop3 sessions · 3 files"]])   # newest project first, index counts
        S = [r for r in tree if r[0] == "S"]
        self.assertEqual([r[1] for r in S], ["s01", "s02"])   # only the selection's project is expanded; live sessions, newest first; the ended one waits behind its row
        self.assertEqual(S[0][3], "Fix the &lt;b>cart&lt;/b> totalT100")                 # To-do label, escaped; live: no «Ended»
        self.assertTrue(S[0][4])
        self.assertEqual(S[1][3], "1 file · a.pyT50")
        S2 = [r for r in tree2 if r[0] == "S"]
        self.assertEqual([r[1] for r in S2], ["old-ended-1"])                                 # shop collapsed once lib holds the selection
        self.assertEqual(S2[0][2:4], ["4 files · x.py · T200 · Ended · old-ende", "4 files · x.pyT200"])         # no To-do label: files · newest file; «Ended» and sid8 only in the title
        self.assertEqual([r[1] for r in tree if r[0] == "F"], ["src/a.py", "new.txt", "lib/same.py"])   # only the selected node's files
        self.assertEqual([r[0] for r in tree].index("F"), [r[1] for r in tree].index("s01") + 1)        # right under the selected session
        self.assertNotIn("<b>cart", raw)
        self.assertEqual((sid, ctx, open_, url), ("old-ended-1", "/w/lib", True, "/api/session/changes?sid=old-ended-1"))
        self.assertEqual(kept, "old-ended-1")                                           # an ended selection stays
        self.assertNotIn("<select", raw)
        self.assertNotRegex(CODE, r"(prompt|firstPrompt|summary|transcript)")          # rule 1: never conversation text

    def _fold(self, body):
        # 3 projects; /w/big has 8 ended sessions b0..b7 (newest first) + live s01 at the oldest time.
        big = [{"sid": "sess-b%d" % i, "t": 900 - i, "n": 1, "top": "f.py"} for i in range(8)] + [{"sid": "s01", "t": 10, "n": 1, "top": "a.py"}]
        ix = {"ok": True, "projects": [{"root": "/w/one", "proj": "one", "t": 990, "n": 1, "sessions": [{"sid": "sess-o1", "t": 990, "n": 1, "top": "o.py"}]},
                                       {"root": "/w/big", "proj": "big", "t": 900, "n": 9, "sessions": big},
                                       {"root": "/w/two", "proj": "two", "t": 800, "n": 1, "sessions": [{"sid": "sess-t1", "t": 800, "n": 1, "top": "t.py"}]}]}
        return h("SESS = " + js([sess(1, state="ask")]) + "; OVCP.ix = " + js(ix) + "; function hhmm(t){ return 'T' + t; }",
                 "const tree = () => { const o = []; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1){ const k = c._a['class'] || '';"
                 " if(/\\bovcpj\\b/.test(k)) o.push(['P', c._a['data-ovcpj'], c._a['aria-expanded']]); if(/\\bovcps\\b/.test(k)) o.push(['S', c._a['data-ovcps']]);"
                 " if(/\\bovcpeh\\b/.test(k)) o.push(['E', c._a['data-ovcpr'], c.textContent, c._a['aria-expanded']]); if(/\\bovcpfl\\b/.test(k)) o.push(['FL']); w(c); } } })(part('ovcpl')); return o; };"
                 " OVCP.open = true; " + body)

    def test_fold_r1_collapsed_except_selection_r2_ended_behind_one_row(self):
        out = self._fold("ovcpSelect('s01', true); ovPaint(); OUT.push(tree());"
                         " clickOn(findBy('data-ovcpa', 'ended')); OUT.push(tree(), [...OVCP.ended]); clickOn(findBy('data-ovcpa', 'ended')); OUT.push(tree());")
        t0, t1, ended, t2 = out
        self.assertEqual([r for r in t0 if r[0] == "P"], [["P", "/w/one", "false"], ["P", "/w/big", "true"], ["P", "/w/two", "false"]])   # R1: one row each, only the selection's expanded
        self.assertEqual(t0[2:5], [["S", "s01"], ["FL"], ["E", "/w/big", "Ended sessions 8", "false"]])   # R2: live, its files, then one row for all ended ones
        self.assertEqual([r[1] for r in t0 if r[0] == "S"], ["s01"])                          # no ended label under the live session's files
        self.assertEqual([r[1] for r in t1 if r[0] == "S"], ["s01"] + ["sess-b%d" % i for i in range(8)])   # a click lists every one, newest first
        self.assertEqual([r[3] for r in t1 if r[0] == "E"], ["true"])
        self.assertEqual(ended, ["/w/big"])
        self.assertEqual(t2, t0)                                                             # a second click folds them again

    def test_fold_r2_selected_ended_shown_r3_collapsed_shows_nothing(self):
        out = self._fold("ovcpSel('sess-b7', '', '/w/big', true); ovPaint(); OUT.push(tree());")
        t = out[0]
        S = [r[1] for r in t if r[0] == "S"]
        self.assertEqual(S, ["s01", "sess-b7"])                                              # the selected one is always shown
        self.assertEqual([r for r in t if r[0] == "E"], [["E", "/w/big", "Ended sessions 8", "false"]])
        self.assertEqual(t.index(["FL"]), t.index(["S", "sess-b7"]) + 1)                  # files under the selected session only
        self.assertNotIn("sess-o1", S)                                                       # R3: collapsed projects list no sessions or files
        self.assertNotIn("sess-t1", S)

    def test_session_row_chevron_folds_its_files(self):
        out = self._fold("const ex = sid => findBy('data-ovcps', sid)._a['aria-expanded']; ovcpSelect('s01', true); ovPaint(); clickOn(findBy('data-ovcpa', 'ended')); OUT.push([ex('s01'), ex('sess-b0')]);"
                         " clickOn(findBy('data-ovcps', 's01')); OUT.push([OVCP.sid, ex('s01'), tree().some(r => r[0] === 'FL')]); ovPaint(); OUT.push(ex('s01'));"
                         " clickOn(findBy('data-ovcps', 's01')); OUT.push([ex('s01'), tree().some(r => r[0] === 'FL')]);"
                         " clickOn(findBy('data-ovcps', 's01')); ovcpSelect('s01', true); ovPaint(); OUT.push(ex('s01'));")
        first, folded, kept, again, picked = out
        self.assertEqual(first, ["true", "false"])                                           # the chevron says which row has its files open
        self.assertEqual(folded, ["s01", "false", False])                                     # second click: files folded, selection (and the diff) kept
        self.assertEqual(kept, "false")
        self.assertEqual(again, ["true", True])
        self.assertEqual(picked, "true")                                                      # picked again from a card: files open

    def test_session_row_time_outside_the_cut_label(self):
        # The time used to be the tail of the label, so a long To-do label cut it away.
        out = self._fold("OVCP.ix.projects[1].sessions[8].todo = 'x'.repeat(200); ovcpSelect('s01', true); ovPaint(); const r = findBy('data-ovcps', 's01');"
                         " OUT.push(r.childNodes.filter(c => c.nodeType === 1).map(c => [c._a['class'], c.textContent]), r._a.title);")
        kids, title = out
        self.assertEqual(kids, [["ovcpsd", ""], ["ovcpsl", "x" * 200], ["ovcpsa", "T10"]])
        self.assertEqual(title, "x" * 200 + " · T10 · s01")                                  # the tooltip holds what the row cuts
        self.assertRegex(CSS_B, r"\.ovcpsl\{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis\}")
        self.assertRegex(CSS_B, r"\.ovcpsa\{flex:none;")

    def test_fold_r2_second_click_toggles_r4_state_survives_repaint(self):
        out = self._fold("ovPaint(); clickOn(findBy('data-ovcpj', '/w/two')); OUT.push(OVCP.root, tree());"
                         " clickOn(findBy('data-ovcpj', '/w/two')); OUT.push(tree()); ovPaint(); ovPaint(); OUT.push(tree());"
                         " clickOn(findBy('data-ovcpj', '/w/two')); OUT.push(tree());"
                         " clickOn(findBy('data-ovcpj', '/w/one')); OUT.push(tree());"
                         " ovcpClose(); OUT.push(OVCP.fold.size, OVCP.ended.size);")
        root, t_open, t_fold, t_kept, t_unfold, t_other, fs, ms = out
        P = lambda t: {r[1]: r[2] for r in t if r[0] == "P"}
        self.assertEqual(root, "/w/two")
        self.assertEqual(P(t_open)["/w/two"], "true")                                      # select + expand
        self.assertIn(["E", "/w/two", "Ended sessions 1", "false"], t_open)
        self.assertEqual(P(t_fold)["/w/two"], "false")                                     # second click folds
        self.assertFalse([r for r in t_fold if r[0] in ("S", "E", "FL")])
        self.assertEqual(t_kept, t_fold)                                                   # R4: fold lives in OVCP, repaints keep it
        self.assertEqual(P(t_unfold)["/w/two"], "true")
        self.assertEqual(P(t_other), {"/w/one": "true", "/w/big": "false", "/w/two": "false"})   # a new selection collapses the old one
        self.assertEqual((fs, ms), (0, 0))                                                 # closing resets the tree state

    def test_state_fills_outrank_the_generated_base_rule(self):
        # 00-core re-emits `.x{background:none}` as `html[data-ui=next] .x{background-color:transparent}`: a bare `.x.on` / `.x:hover` fill never showed.
        css = re.sub(r"/\*.*?\*/", "", CSS_B, flags=re.S)
        fills = [m for m in re.findall(r"([^{}]+)\{([^{}]*)\}", css) if re.search(r"(:hover|\.on)\s*(,|$)", m[0].strip()) and "background:" in m[1] and "ovcpg" not in m[0]]
        self.assertGreaterEqual(len(fills), 5)
        for sel, _body in fills:
            self.assertTrue(sel.strip().startswith("html[data-ui] "), sel)

    def test_fold_nits_top_row_never_folds(self):
        out = self._fold("OVCP.ix = null; ovcpSel('', '/w/new', '/w/new', true); ovPaint(); clickOn(findBy('data-ovcpj', '/w/new')); OUT.push(OVCP.fold.size, findBy('data-ovcpj', '/w/new')._a['aria-expanded']);"
                         " ovcpSel('sess-new', '', '', true); ovPaint(); clickOn(findBy('data-ovcps', 'sess-new')); OUT.push(OVCP.fold.size, findBy('data-ovcps', 'sess-new')._a['aria-expanded']);")
        self.assertEqual(out, [0, "true", 0, "true"])                                         # the pre-index top rows are not folded

    def test_fold_short_file_list_marked_few(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(LIST) + "); await tick(); OUT.push(part('ovcpfl')._a['class']);"
                " const L = JSON.parse(JSON.stringify(" + js(LIST) + ")); for(let i = 0; i < 6; i++) L.repos[0].files.push({rel: 'x' + i + '.py', st: 'M', add: 1, del: 0, t: 1});"
                " OVCP.d = L; ovcpPaint(FEED); OUT.push(part('ovcpfl')._a['class']);")
        self.assertEqual(out, ["ovcpfl few", "ovcpfl"])                                   # header + 3 files: natural height; 10 rows: fills the column

    def test_fold_open_group_min_is_its_rows(self):
        out = self._wt("OUT.push(findBy('data-ovcpj', '/w/app')._a, null); clickOn(findBy('data-ovcpj', '/w/app/.claude/worktrees/wt-a'));"
                       " const L = JSON.parse(JSON.stringify(" + js(LIST) + ")); for(let i = 0; i < 6; i++) L.repos[0].files.push({rel: 'x' + i + '.py', st: 'M', add: 1, del: 0, t: 1});"
                       " reply('/api/session/changes?root=', L); await tick(); let g = null; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1){"
                       " if(/\\bfx\\b/.test(c._a['class'] || '')) g = c; w(c); } } })(part('ovcpl')); OUT.push(g._a.style, g._a['class']);")
        _a, _n, style, cls = out
        self.assertEqual(cls, "ovcpjg fx")
        self.assertEqual(style, "--ovcpgm:%dpx" % (28 + 2 * 24 + 2 * 26 + 24))         # group row, main's live session + «Ended sessions», 2 sub-rows, wt-a's «Ended sessions»

    def _wt(self, body, extra=None, sel="ovcpSelect('s01', true);"):
        # Group /w/app (main, 2 sessions) + worktrees /w/app/.claude/worktrees/wt-a (7 sessions) and wt-b; /w/solo carries a main with one member; /w/plain none.
        wa = [{"sid": "sess-a%d" % i, "t": 700 - i, "n": 3, "top": "a.py"} for i in range(7)]
        P = [{"root": "/w/app/.claude/worktrees/wt-a", "proj": "app", "t": 900, "n": 3, "main": "/w/app", "mproj": "app<x>", "sessions": wa},
             {"root": "/w/plain", "proj": "plain", "t": 850, "n": 2, "sessions": [{"sid": "sess-p1", "t": 850, "n": 2, "top": "p.py"}]},
             {"root": "/w/app", "proj": "app", "t": 800, "n": 4, "main": "/w/app", "mproj": "app<x>", "sessions": [
                 {"sid": "s01", "t": 800, "n": 4, "top": "m.py"}, {"sid": "sess-a0", "t": 790, "n": 4, "top": "m.py"}]},
             {"root": "/w/app/.claude/worktrees/wt-b", "proj": "app", "t": 600, "n": 1, "main": "/w/app", "mproj": "app<x>", "sessions": [{"sid": "sess-b1", "t": 600, "n": 1, "top": "b.py"}]},
             {"root": "/w/solo/.claude/worktrees/w1", "proj": "solo", "t": 500, "n": 1, "main": "/w/solo", "mproj": "solo", "sessions": [{"sid": "sess-s1", "t": 500, "n": 1, "top": "s.py"}]},
             {"root": "/w/odd", "proj": "odd", "t": 400, "n": 1, "main": 7, "mproj": None, "sessions": [{"sid": "sess-d1", "t": 400, "n": 1, "top": "d.py"}]}]
        ix = {"ok": True, "partial": False, "projects": P + (extra or [])}
        return h("SESS = " + js([sess(1, state="ask")]) + "; OVCP.ix = " + js(ix) + "; function hhmm(t){ return 'T' + t; }",
                 "const tree = () => { const o = []; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1){ const k = c._a['class'] || '';"
                 " if(/\\bovcpj\\b/.test(k)) o.push([/\\bwt\\b/.test(k) ? 'W' : 'P', c._a['data-ovcpj'], c.textContent, c._a['aria-expanded']]);"
                 " if(/\\bovcps\\b/.test(k)) o.push(['S', c._a['data-ovcps'], c._a['data-ovcpj']]); if(/\\bovcpeh\\b/.test(k)) o.push(['E', c._a['data-ovcpr'], c.textContent]);"
                 " if(/\\bovcpfl\\b/.test(k)) o.push(['FL']); w(c); } } })(part('ovcpl')); return o; };"
                 " OVCP.open = true; " + sel + " ovPaint(); " + body)

    def test_r1_group_row_name_and_sums(self):
        t = self._wt("OUT.push(tree());")[0]
        P = [r for r in t if r[0] == "P"]
        self.assertEqual([r[1] for r in P], ["/w/app", "/w/plain", "/w/solo/.claude/worktrees/w1", "/w/odd"])   # group at its newest member's slot
        self.assertEqual(P[0][2], "app&lt;x>2 worktrees · 9 sessions · 8 files")             # mproj; distinct sids (sess-a0 in two members once); 3 + 4 + 1 files

    def test_r2_group_expands_to_wt_subrows_with_ended_rule(self):
        out = self._wt("OUT.push(tree()); clickOn(findBy('data-ovcpj', '/w/app/.claude/worktrees/wt-a')); OUT.push(tree());"
                       " clickOn(findBy('data-ovcpr', '/w/app/.claude/worktrees/wt-a')); OUT.push(tree());")
        t0, t1, t2 = out
        g0 = [r for r in t0 if r[0] != "P" or r[1] == "/w/app"]
        self.assertEqual([r[:2] for r in g0][:6], [["P", "/w/app"], ["S", "s01"], ["FL"], ["E", "/w/app"], ["W", "/w/app/.claude/worktrees/wt-a"], ["W", "/w/app/.claude/worktrees/wt-b"]])   # main's sessions, then sub-rows
        W = {r[1]: r for r in t0 if r[0] == "W"}
        self.assertEqual(W["/w/app/.claude/worktrees/wt-a"][2:], ["wt-a7 sessions · 3 files", "false"])          # folder name · sessions · files, closed
        S1 = [r for r in t1 if r[0] == "S" and r[2] == "/w/app/.claude/worktrees/wt-a"]
        self.assertEqual(S1, [])
        self.assertIn(["E", "/w/app/.claude/worktrees/wt-a", "Ended sessions 7"], t1)
        self.assertEqual(t1.index(["FL"]), [r[:2] for r in t1].index(["W", "/w/app/.claude/worktrees/wt-a"]) + 1)   # sub-row = its files
        self.assertEqual(len([r for r in t2 if r[0] == "S" and r[2] == "/w/app/.claude/worktrees/wt-a"]), 7)

    def test_r2_group_row_fetches_main_wt_row_fetches_wt(self):
        out = self._wt("GETS = []; clickOn(findBy('data-ovcpj', '/w/app')); OUT.push(OVCP.root, GETS.filter(u => u.indexOf('/api/session/changes') === 0), txt('ovcph'));"
                       " GETS = []; clickOn(findBy('data-ovcpj', '/w/app/.claude/worktrees/wt-b')); OUT.push(OVCP.root, GETS.filter(u => u.indexOf('/api/session/changes') === 0));")
        r1, g1, head, r2, g2 = out
        self.assertEqual((r1, g1), ("/w/app", ["/api/session/changes?root=%2Fw%2Fapp"]))
        self.assertIn("app&lt;x> · All sessions", head)                                         # the group is named by its main
        self.assertEqual((r2, g2), ("/w/app/.claude/worktrees/wt-b", ["/api/session/changes?root=%2Fw%2Fapp%2F.claude%2Fworktrees%2Fwt-b"]))

    def test_r3_unmarked_and_single_member_stay_top_level(self):
        t = self._wt("OUT.push(tree(), ovcpNodes().map(n => [n.root, !!n.grp]));")
        tree, nodes = t
        self.assertEqual(nodes, [["/w/app", True], ["/w/plain", False], ["/w/solo/.claude/worktrees/w1", False], ["/w/odd", False]])
        P = {r[1]: r[2] for r in tree if r[0] == "P"}
        self.assertTrue(P["/w/solo/.claude/worktrees/w1"].startswith("solo1 session"))    # a main with one member: a plain row, no worktree count
        self.assertNotIn("worktree", P["/w/odd"])                                          # a non-string main is ignored

    def test_r4_top_level_rows_group_once(self):
        out = self._wt("OUT.push(ovcpNodes().length, ovFilesN({sid: 'sess-a0'}));", sel="")
        self.assertEqual(out[0], 4)                                                        # 6 index projects -> 4 rows
        self.assertEqual(out[1], 3)                                                        # card chip: the session's own n, unchanged

    def test_group_names_escaped(self):
        S = "<img src=x onerror=1>"
        t = self._wt("OUT.push(part('ovcpl')._sh || '');", extra=[
            {"root": "/w/" + S, "proj": S, "t": 1, "n": 1, "main": "/w/m" + S, "mproj": S, "sessions": [{"sid": "sess-x1", "t": 1, "n": 1, "top": "x"}]},
            {"root": "/w/m" + S, "proj": S, "t": 1, "n": 1, "main": "/w/m" + S, "mproj": S, "sessions": [{"sid": "sess-x2", "t": 1, "n": 1, "top": "x"}]}], sel="")[0]
        self.assertNotIn("<img", t)
        self.assertIn("&lt;img src=x onerror=1>", t)

    def test_fold_css_chevron_compact_rows(self):
        self.assertRegex(CSS_B, r"\.ovcps::before,\.ovcpeh::before,\.ovcpj::before\{content:''[^}]*border-right")            # chevron drawn by CSS borders, not a glyph
        self.assertIn(".ovcpj[aria-expanded=true]::before{transform:rotate(45deg)", CSS_B)
        self.assertRegex(CSS_B, r"\.ovcpj\{height:28px")
        self.assertRegex(CSS_B, r"\.ovcpjm\{[^}]*margin-left:auto")                         # meta right-aligned
        self.assertIn(".ovcpl>.ovcpjg.fx{flex:0 1 auto;min-height:calc(var(--ovcpgm,0px) + 120px);", CSS_B)   # open group: content height, never under rows + 120px
        self.assertNotRegex(CSS_B, r"\.ovcpjg\.fx\{[^}]*min-height:0")                           # ⚠min-height:0 let it shrink to 1px over the next rows
        self.assertNotIn("max-content", re.sub(r"/\*.*?\*/", "", CSS_B, flags=re.S))           # ⚠with a basis-0 box it pinned the box at 120px
        self.assertIn(".ovcpjg.fx>.ovcpfl{flex:0 1 auto;min-height:120px}", CSS_B)
        for k, px in (("j", 28), ("wt", 26), ("s", 24)):                                      # 49d OVCP_ROW_H = the 63b row heights
            self.assertIn("%s: %d" % (k, px), SRC)
        for rule in (".ovcpj{height:28px", ".ovcpj.wt{height:26px", ".ovcps,.ovcpeh{height:24px"):
            self.assertIn(rule, CSS_B)
        self.assertIn(".ovcpjg.fx>.ovcpfl.few{flex:none;min-height:0}", CSS_B)
        self.assertIn(".ovcpl{flex:0 0 auto;display:flex;flex-direction:column;", CSS_B)
        self.assertNotRegex(CSS_B, r"\.ovcpfl\{[^}]*max-height")                                  # a vh cap overflowed at 15 projects
        self.assertNotRegex(SRC, r"[\u25b8\u25be]")

    def test_r3_project_lists_every_file_tagged_no_comments(self):
        ix = {"ok": True, "projects": [{"root": "/w/app", "proj": "app", "t": 9, "n": 2, "sessions": [
            {"sid": "s01", "t": 9, "n": 1, "todo": "Cart <total>"}, {"sid": "old-ended-1", "t": 8, "n": 2, "top": "b.py"}, {"sid": "old-ended-2", "t": 7, "n": 1, "top": "b.py"}]}]}
        pj = {"ok": True, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [
            {"rel": "a.py", "add": 1, "del": 0, "sids": ["s01", "old-ended-1"]}, {"rel": "b.py", "add": 2, "del": 1, "sids": ["old-ended-1", "old-ended-2", "s01"]}]}]}
        out = h("SESS = " + js([sess(1, state="ask", sid="s01")]) + "; OVCP.ix = " + js(ix) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes?sid=s01', " + js(LIST) + "); await tick();"
                " clickOn(findBy('data-ovcpj', '/w/app')); OUT.push(OVCP.sid, OVCP.root, GETS.slice(-1)[0]);"
                " reply('/api/session/changes?root=', " + js(pj) + "); await tick(); OUT.push(rowsOf(), part('ovcpl')._sh);"
                " reply('/api/git/diff?cwd=%2Fw%2Fapp&scope=b:abc1234&path=a.py', {ok: true, diff: '@@ -1 +1 @@' + NL + '+p'}); await tick(); OUT.push(RVN.slice(-2), txt('ovcpft'), part('ovcph')._sh, GETS.filter(u => u.indexOf('/api/git/diff') === 0));")
        sid, root, url, rows, raw, rvn, foot, head, diffs = out
        self.assertEqual((sid, root, url), ("", "/w/app", "/api/session/changes?root=%2Fw%2Fapp"))
        self.assertEqual([r[0] for r in rows], ["a.py", "b.py"])
        self.assertIn("Cart &lt;total>", raw)                                            # session labels as tags, escaped
        self.assertIn("<span class=ovcptg>+1</span>", raw)                               # ≤2 tags + «+N»
        self.assertEqual(diffs[-1], "/api/git/diff?cwd=%2Fw%2Fapp&scope=b:abc1234&path=a.py")   # base from the project reply
        self.assertEqual(rvn[0], ["set", "", "/w/app"])                                 # no session: 88e draws no comment gutter
        self.assertEqual(foot, "")
        self.assertIn("All sessions", head)
        self.assertNotIn("data-ovcpa=log", head)                                        # «Work log» is per session

    def test_r2_counts_from_index_not_loaded_list(self):
        out = h("SESS = " + js([sess(1, state="ask", project="p01")]) + "; FHL = {ok: true, last_sid: {s01: 1}};",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', {ok: true, repos: [{root: '/w/app', proj: 'app', base: '', kind: 'head', files: [{rel: 'only.py', add: 1, del: 0}]}]});"
                " await tick(); OUT.push(part('ovcpl').textContent);")
        self.assertIn("3 sessions · 3 files", out[0])                                   # project and session numbers = index n (server: same row rule)
        self.assertIn("3 files · a.py", out[0])
        self.assertNotRegex(CODE, r"FHL\.(by_sid|files|sid_meta)")                      # never raw file-history counts

    def test_r2_refetch_budget(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "ovcpSync(ovLive(SESS)); OVCP.open = true; ovcpTick(1000); reply('/api/session/changes', " + js(LIST) + "); await tick(); const n0 = GETS.length;"
                " ovcpTick(1000 + 14000); OUT.push(GETS.length - n0); ovcpTick(1000 + 15000); OUT.push(GETS.length - n0);"
                " reply('/api/session/changes', 'fail'); await tick(); OUT.push(OVCP.d.ok, OVCP.err);"
                " OVCP.open = false; ovcpTick(1000 + 60000); OUT.push(GETS.length - n0);"
                " const ix = () => GETS.filter(u => u.indexOf('?index=1') > 0).length; OVCP.ixAt = 0; GETS = []; mainView = 'x';"   # no repaint from the index reply (its ovPaint would tick on the real clock)
                " ovcpTick(5000); reply('/api/session/changes?index=1', 'fail'); await tick(); OUT.push(ix(), OVCP.ix.ok, OVCP.ix.projects.length);"
                " ovcpTick(5000 + 59000); OUT.push(ix()); ovcpTick(5000 + 60000); OUT.push(ix());")
        self.assertEqual(out[:5], [0, 1, True, True, 1])                                # a failed refresh keeps the last list and says so; closed = no list fetch
        self.assertEqual(out[5:], [1, True, 1, 1, 2])                                   # closed: index every 60 s; a failed one keeps the last good index

    # R3 ──────────────────────────────────────────────────────────────────────
    def test_r3_list_only_from_reply_same_dimmed_last(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + "; FHL = {ok: true, files: [{p: '/w/app/other.py', rel: 'other.py'}], last_sid: {s01: 1}};",
                "OVCP.open = true; ovPaint(); OUT.push(GETS[0]); reply('/api/session/changes', " + js(LIST) + "); await tick(); OUT.push(rowsOf(), OVCP.pick);")
        url, rows, pick = out
        self.assertEqual(url, "/api/session/changes?sid=s01")                           # per session
        self.assertEqual([r[0] for r in rows], ["src/a.py", "new.txt", "lib/same.py"])  # reply only; restored file last
        self.assertIn("sm", rows[2][1].split())
        self.assertIn("No net change", rows[2][2])
        self.assertEqual(pick, {"root": "/w/app", "rel": "src/a.py"})

    def test_r3_same_file_never_auto_picked_click_shows_note(self):
        d = {"ok": True, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [{"rel": "x.py", "add": 0, "del": 0, "same": True}]}]}
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(d) + "); await tick(); OUT.push(OVCP.pick, txt('ovcpb'));"
                " clickOn(findBy('data-ovcpp', 'x.py')); OUT.push(txt('ovcpb'), GETS.filter(u => u.indexOf('/api/git/diff') === 0).length);"
                " clickOn(findBy('data-ovcpa', 'win')); OUT.push(CALLS);")
        self.assertIsNone(out[0])
        self.assertEqual(out[1], "Select a file to show its diff")
        self.assertIn("Edited, then restored — no difference from session start", out[2])
        self.assertIn("Open in window", out[2])
        self.assertEqual(out[3], 0)                                                     # no diff body fetched
        self.assertEqual(out[4], [["loadDiff", "/w/app", "x.py", "b:abc1234", "s01", "s01"]])

    def test_r3_paths_escaped(self):
        d = {"ok": True, "repos": [{"root": "/w/<r>", "proj": "<p>", "base": "abc1234", "kind": "start", "files": [{"rel": "a<img src=x>.py", "add": 1, "del": 0}]}]}
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(d) + "); await tick(); OUT.push(part('ovcpl')._sh);")
        self.assertNotIn("<img", out[0])
        self.assertNotIn("<p>", out[0])
        self.assertIn("a&lt;img src=x>.py", out[0])

    # R4 ──────────────────────────────────────────────────────────────────────
    def test_r4_body_url_scope_and_no_popup_classes(self):
        d = {"ok": True, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [{"rel": "src/a b.py", "add": 1, "del": 0}]},
                                   {"root": "/w/lib", "proj": "lib", "base": "", "kind": "head", "files": [{"rel": "n.txt", "add": 1, "del": 0, "untr": True}]}]}
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(d) + "); await tick(); OUT.push(GETS.filter(u => u.indexOf('/api/git/diff') === 0));"
                " clickOn(findBy('data-ovcpp', 'n.txt')); OUT.push(GETS.filter(u => u.indexOf('/api/git/diff') === 0).slice(-1)[0]);"
                " OUT.push(part('ovcph')._sh + part('ovcpl')._sh + part('ovcpb')._sh + part('ovcpft')._sh);")
        first, untr, markup = out
        self.assertEqual(first, ["/api/git/diff?cwd=%2Fw%2Fapp&scope=b:abc1234&path=src%2Fa%20b.py"])
        self.assertEqual(untr, "/api/git/diff?cwd=%2Fw%2Flib&scope=work&path=n.txt&new=n.txt")
        for bad in ("dfi", "data-fi", "dwsbs", "dwfull", "dgrip", "dfc", "dscb", "dtb", "data-dnav"):   # 35c document-handler classes
            self.assertNotRegex(markup, r"(class=\"?[^>]*\b" + bad + r"\b|" + bad + "=)", bad)
            self.assertNotRegex(CODE, r"[ .'\"]" + bad + r"[ '\"=\]]", bad)
        self.assertNotRegex(CODE, r"\bdiffBody\(")
        self.assertNotRegex(CODE, r"\b(diffPick|sbsOn|diffRepo|diffData)\s*=")         # never writes popup globals

    def test_r4_gutter_carries_path_with_shipped_renderers(self):
        out = h("SESS = " + js([sess(1, state="ask", sid="sess-0001")]) + ";",                 # 88e accepts 6-80 char sids only
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(LIST) + "); await tick();"
                " reply('/api/git/diff', {ok: true, diff: 'diff --git a/src/a.py b/src/a.py' + NL + '@@ -1 +1,2 @@' + NL + ' k' + NL + '+n'}); await tick();"
                " OUT.push(OVCP.body.html, RVN_PANE);"
                " OVCP.sbs = true; ovcpPaint(FEED); OUT.push(OVCP.body.html);", real=True)
        uni, rp, sbs = out
        self.assertEqual(rp, {"sid": "sess-0001", "repo": "/w/app"})                          # pane target set before rendering
        for body in (uni, sbs):
            self.assertIn('data-rvp="src/a.py"', body)                                  # same path argument the popup passes
            self.assertIn('class=rvnb tabindex=-1 data-rn="2"', body)                   # «+» gutter on the added row

    def test_r4_line_comments_hook_and_editor_kept(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(LIST) + "); await tick();"
                " reply('/api/git/diff', {ok: true, diff: '@@ -1 +1 @@' + NL + '+v1'}); await tick(); OUT.push(RVN.slice(), txt('ovcpft'));"
                " RVE = true; const L2 = JSON.parse(JSON.stringify(OVCP.d)); L2.repos[0].files[0].add = 4; OVCP.d = L2; ovcpPaint(FEED);"
                " reply('/api/git/diff', {ok: true, diff: '@@ -1 +1 @@' + NL + '+v2'}); await tick(); OUT.push(txt('ovcpb').indexOf('+v1') >= 0);"
                " RVE = false; ovcpPaint(FEED); OUT.push(txt('ovcpb').indexOf('+v2') >= 0);"
                " clickOn(findBy('data-ovcpa', 'rv')); OUT.push(CALLS);")
        rvn, foot, kept, fresh, calls = out
        self.assertEqual(rvn, [["drop"], ["set", "s01", "/w/app"], ["set", "s01", "/w/app"], ["paint", "ovcpb"]])   # drop on selecting, set before rendering, painted after
        self.assertIn("2 comments", foot)
        self.assertIn("Request changes", foot)
        self.assertTrue(kept)                                                          # open editor: the same file is not replaced
        self.assertTrue(fresh)
        self.assertEqual(calls, [["rvOpen", "/w/p01", "s01"]])                         # 88c drawer previews and confirms; the pane sends nothing

    def test_l2_editor_on_one_file_never_freezes_another(self):
        # An open comment editor on file A must not leave file B (or another session) on «Loading…».
        out = h("SESS = " + js([sess(1, state="ask"), sess(2)]) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(LIST) + "); await tick();"
                " reply('/api/git/diff', {ok: true, diff: '@@ -1 +1 @@' + NL + '+fileA'}); await tick(); RVE = true; RVN = [];"
                " clickOn(findBy('data-ovcpp', 'new.txt')); OUT.push(txt('ovcpb'));"
                " reply('/api/git/diff', {ok: true, diff: '@@ -0,0 +1 @@' + NL + '+fileB'}); await tick(); OUT.push(txt('ovcpb'), RVN.slice());"
                " RVE = true; clickOn(findBy('data-ovcpp', 'new.txt')); OUT.push(RVE);"                    # same file again: its editor stays
                " ovcpSelect('s02', true); ovPaint(); OUT.push(RVE);")
        loading, body, rvn, same, other = out
        self.assertIn("Loading", loading)
        self.assertIn("+fileB", body)
        self.assertEqual(rvn[0], ["drop"])                     # dropped on the pick, before the new diff renders
        self.assertTrue(same)
        self.assertFalse(other)                                # another session drops it too

    def test_l6_head_restored_ignored_renamed_rows(self):
        # kind head: no session-start wording; ignored and a rename's old path: dimmed, no count, never auto-picked, no body fetch.
        L = {"ok": True, "partial": False, "repos": [{"root": "/w/app", "proj": "app", "base": "", "kind": "head", "files": [
            {"rel": "dist/out.js", "st": "!", "add": None, "del": None, "ign": True, "t": 990},
            {"rel": "old/name.py", "st": "R", "add": None, "del": None, "same": False, "t": 980},
            {"rel": "lib/same.py", "st": "M", "add": 0, "del": 0, "same": True, "t": 970},
            {"rel": "new/name.py", "st": "R", "add": 1, "del": 0, "t": 960}]}]}
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(L) + "); await tick();"
                " OUT.push(rowsOf(), OVCP.pick, GETS.filter(u => u.indexOf('/api/git/diff') === 0));"
                " for(const p of ['dist/out.js', 'old/name.py', 'lib/same.py']){ clickOn(findBy('data-ovcpp', p)); OUT.push(txt('ovcpb')); }"
                " OUT.push(GETS.filter(u => u.indexOf('/api/git/diff') === 0).length);")
        rows, pick, diffs, ign, ren, same, n = out
        self.assertEqual([r[0] for r in rows], ["new/name.py", "dist/out.js", "old/name.py", "lib/same.py"])   # quiet rows last
        lab = {r[0]: (r[1], r[2]) for r in rows}
        self.assertIn(" sm", lab["dist/out.js"][0])
        self.assertIn("Ignored by git", lab["dist/out.js"][1])
        self.assertIn("Renamed", lab["old/name.py"][1])
        for p_ in ("dist/out.js", "old/name.py"):
            self.assertNotIn("No net change", lab[p_][1])
            self.assertNotRegex(lab[p_][1], r"[+−]\d")                                  # no count
        self.assertEqual(pick, {"root": "/w/app", "rel": "new/name.py"})                  # never auto-picked
        self.assertEqual(len(diffs), 1)
        self.assertIn("Ignored by git", ign)
        self.assertIn("Renamed", ren)
        self.assertIn("no uncommitted change", same)
        self.assertNotIn("session start", same)                                          # kind head has no session-start base
        self.assertEqual(n, 1)                                                           # quiet rows fetch no body

    def test_r1_card_grid_unchanged_layer_fixed_css(self):
        self.assertIn('grid-template-columns:minmax(0,1fr) min(var(--spw,380px),60%);grid-template-areas:"ses side"', CSS)   # sessions | side column (panel + 49e box); the layer takes no area
        self.assertIn("@media (max-width:1599px){.ovg{grid-template-columns:minmax(0,1fr) min(var(--spw,340px),60%)}}", CSS)
        for gone in ("chg", "ovcp", "--ovcpw"):
            self.assertNotIn(gone, re.sub(r"/\*.*?\*/", "", CSS, flags=re.S), gone)                                  # the layer takes no grid column or row
        lay = re.search(r"\n\.ovcp\{([^}]*)\}", CSS_B).group(1)
        for part_ in ("position:fixed", "top:var(--ovcpt,48px)", "right:0", "bottom:0", "width:var(--ovcpw,75vw)",
                      "min-width:min(640px,calc(100vw - 48px))", "max-width:calc(100vw - 48px)"):
            self.assertIn(part_, lay)
        self.assertIn(".ovcp[hidden]{display:none}", CSS_B)
        self.assertRegex(CSS_B, r"@media \(max-width:999px\)\{\.ovcpm\{flex-direction:column\}")                    # list above the diff below 1000px
        self.assertNotRegex(re.sub(r"/\*.*?\*/", "", CSS_B, flags=re.S), r"\.ovg\b|\.ovcpf\b|sticky")
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,6}\b", re.sub(r"var\([^)]*\)|/\*.*?\*/", "", CSS_B, flags=re.S)), [])                       # colours only as var() fallbacks

    def test_r2_width_pref_clamped_fold_pref_ignored(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OUT.push(OVCP.w, OVCP.fold.size > 0, OVCP.sbs, ovcpW('abc'), ovcpW(100), ovcpW(700.4), ovcpW(99999));"
                " ovcpSetW(5000, true); OUT.push(LS['chouette.ovcp.w'], FEED.style['--ovcpw']);"
                " ovcpSetW(0, true); OUT.push('chouette.ovcp.w' in LS, '--ovcpw' in FEED.style);"
                " ovcpOpen(); clickOn(findBy('data-ovcpa', 'sbs')); OUT.push(LS['chouette.ovcp.sbs'], OVCP.sbs, LS['chouette.ovcp.fold'], OVCP.open);",
                ls="LS['chouette.ovcp.w'] = '100'; LS['chouette.ovcp.fold'] = '1'; LS['chouette.ovcp.sbs'] = '1';")
        self.assertEqual(out[:7], [640, False, True, 0, 640, 700, 3840])                # saved 100 → 640 min; the old fold pref seeds no tree fold
        self.assertEqual(out[7:9], ["3840", "3840px"])
        self.assertEqual(out[9:11], [False, False])                                     # default = no property: CSS 75vw
        self.assertEqual(out[11:], ["0", False, "1", True])                             # an old fold pref is neither read nor written
        dflt = h("", "OUT.push(OVCP.w, OVCP.sbs, OVCP.open);")
        self.assertEqual(dflt, [0, False, False])                                       # default: closed, unified, 75vw


if __name__ == "__main__":
    unittest.main()
