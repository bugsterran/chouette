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
function ficon(n){ return '<svg class=fic></svg>'; }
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
FEED.innerHTML = '<div class=ovw><div class=ovkr><div class=ovk></div><button class=ovcpo data-ovcpa=open></button></div><div class=ovg><section class=ovses></section></div>'
  + '<section class=ovcp id=ovcp data-mkeep hidden></section></div>';
document.querySelector = q => /ovcpo/.test(q) ? find(FEED, 'ovcpo') : /\.ovcp\b/.test(q) ? find(FEED, 'ovcp') : null;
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
"""
# Shipped 30-diff renderers + 88e gutter (R4): a pane body row must carry the «+» gutter for its path, as in the popup.
REAL_R = ("const agLang = p => 'none';\nconst RVN_SID = '';\nlet RVN_PANE = {sid: '', repo: ''}, RVN_ED = null;\n" + _const("proseCls", "30-diff.js") + "\n"
          + "\n".join(js_fn(n) for n in ("diffHtml", "sbsHtml", "sbsRows", "inlineMark", "dhl", "rvnGut", "rvnAttr", "rvnSid", "rvnPaneSet", "rvnEditing")) + "\n")
LIST = {"ok": True, "partial": False, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [
    {"rel": "src/a.py", "st": "M", "add": 3, "del": 1, "t": 900},
    {"rel": "lib/same.py", "st": "M", "add": 0, "del": 0, "same": True, "t": 950},
    {"rel": "new.txt", "st": "A", "add": 2, "del": 0, "untr": True, "t": 800}]}]}


def h(pre, body, ls="", real=False):
    """Harness: H2 + stubs, optional LS presets before 49d loads, then an async body that fills OUT."""
    return run(H2 + FAKE_DOM + DOT + BASE + (REAL_R if real else FAKE_R) + ls + "\n" + SRC + "\n" + pre
               + "\n(async () => { const OUT = []; " + body + " console.log(JSON.stringify(OUT)); })().catch(e => { console.error(e.stack); process.exit(1); });")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewChanges(unittest.TestCase):
    # R1 ──────────────────────────────────────────────────────────────────────
    def test_r2_head_click_opens_layer_no_popup(self):
        out = h("SESS = " + js([sess(1, branch="dev", cwd="/w/app"), sess(2, cwd="/w/b")]) + ";",
                "FEED.innerHTML = '<div class=ovw><div class=ovg>' + ovSessHtml(ovLive(SESS), true) + '</div><section class=ovcp data-mkeep hidden></section></div>';"
                " OVCP.sid = 'x'; OVCP.sid = ''; GETS = []; CALLS = [];"
                " clickOn(findBy('data-ovsid', 's02')); OUT.push(OVCP.open && FOCUS.indexOf('ovcp') >= 0); OUT.push(OVCP.sid, OVCP.pin, CALLS.slice(), GETS.slice());"
                " reply('/api/session/changes', " + js(LIST) + "); await tick();"
                " OUT.push(rowsOf()); reply('/api/git/diff', {ok: true, diff: 'diff --git a/src/a.py b/src/a.py' + NL + '@@ -1 +1 @@' + NL + '-x' + NL + '+y'}); await tick();"
                " OUT.push(txt('ovcpb').indexOf('+y') >= 0, OVCP.body.html.indexOf('class=\"sbs uni\" data-rvp=\"src/a.py\"') >= 0, CALLS);")
        opened, sid, pin, calls, gets, rows, has_y, uni, calls2 = out
        self.assertTrue(opened)                                                        # opened by the click, focus moved into it
        self.assertEqual((sid, pin), ("s02", True))
        self.assertEqual(calls, [])                                                    # no sessOpenRow, loadDiff or popup
        self.assertEqual(gets, ["/api/session/changes?sid=s02"])
        self.assertEqual(rows[0][0], "src/a.py")
        self.assertIn("+3 −1", rows[0][2])                                         # +a −d on each changed row
        self.assertTrue(has_y and uni)                                                 # body = diffHtml (unified default) in place
        self.assertEqual(calls2, [])

    def test_r2_changes_button_opens_layer_focus_returns(self):
        out = h("SESS = " + js([sess(1, branch="dev", cwd="/w/app")]) + ";",
                "const btn = El('button', {class: 'ovdf'}); const b = {hasAttribute: k => k === 'data-ovcwd' || k === 'data-ovsid', getAttribute: () => null, dataset: {ovcwd: '/w/app', ovsid: 's01'}, nodeType: 1};"
                " ovcpSelect('s01', true, btn); OUT.push(OVCP.sid, OVCP.open, OVCP.ret === btn, CALLS, Object.keys(LS).filter(k => k.indexOf('fold') >= 0));"
                " FOCUS = []; ovcpDocKey(esc_('Escape')); OUT.push(OVCP.open, FOCUS.slice());"
                " ovClick({target: {closest: q => b}}); OUT.push(OVCP.open);")
        self.assertEqual(out, ["s01", True, True, [], [], False, ["ovdf"], True])       # no fold pref · Esc returns focus to the clicked button

    def test_r2_opens_only_on_click_and_closes(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "ovPaint(); ovPaint(); OUT.push(OVCP.sid, OVCP.open, GETS.slice());"                       # auto-pick never opens or fetches
                " clickOn(find(FEED, 'ovcpo')); OUT.push(OVCP.open, GETS.slice()); reply('/api/session/changes', " + js(LIST) + "); await tick();"
                " for(let i = 0; i < 3; i++) ovPaint(); OUT.push(OVCP.open, rowsOf().length);"              # polls keep it open and filled
                " const pre = esc_('Escape'); pre.defaultPrevented = true; ovcpDocKey(pre); OUT.push(OVCP.open);"   # 88e editor / popover Esc came first
                " const inside = {closest: q => ({}), isConnected: true}; ovcpDocClick({target: inside}); OUT.push(OVCP.open);"
                " ovcpDocClick({target: {closest: q => null, isConnected: false}}); OUT.push(OVCP.open);"   # a node a repaint replaced
                " FOCUS = []; ovcpDocClick({target: {closest: q => null, isConnected: true}}); OUT.push(OVCP.open, FOCUS.slice());"
                " clickOn(find(FEED, 'ovcpo')); clickOn(findBy('data-ovcpa', 'close')); OUT.push(OVCP.open, FOCUS.slice());"
                " ovcpOpen(); ovcpDocKey(esc_('Enter')); OUT.push(OVCP.open);")
        self.assertEqual(out[:3], ["s01", False, []])
        self.assertEqual(out[3:5], [True, ["/api/session/changes?sid=s01"]])
        self.assertEqual(out[5:7], [True, 3])
        self.assertEqual(out[7:10], [True, True, True])
        self.assertEqual(out[10:12], [False, []])                                       # outside click closes, focus left where the person clicked
        self.assertEqual(out[12:14], [False, ["ovcp", "ovcpo"]])                       # «Close» returns focus to the opener
        self.assertTrue(out[14])

    def test_r1_opener_label_and_host_markup(self):
        meta = {"s01": {"proj": "shop", "n": 2, "top": "a.py"}}
        out = h("SESS = " + js([sess(1, state="ask", project="p01")]) + "; FHL = {ok: true, last_sid: {s01: 5}, sid_meta: " + js(meta) + "};",
                "OUT.push(ovcpOpenerHtml()); ovPaint(); OUT.push(ovcpOpenerHtml(), ovHtml()); OVCP.open = true; OUT.push(ovHtml());")
        empty, picked, closed, opened = out
        self.assertIn(">Changes</button>", empty)                                      # nothing picked: «Changes» only
        self.assertIn(">Changes · shop · 2 files</button>", picked)
        self.assertIn("aria-expanded=false", picked)
        self.assertIn('title="Open this session\'s changed files · s01"', picked)      # sid8 only in the tooltip
        self.assertRegex(closed, r"^<div class=ovw><div class=ovkr><div class=ovk .*?</div><button type=button class=ovcpo [^>]*>[^<]*</button></div><div class=\"ovg\">")
        self.assertRegex(closed, r"</div><section class=\"ovcp\" id=ovcp data-mkeep [^>]* hidden></section></div>$")   # last child of .ovw, outside the grid
        self.assertEqual(closed.count('class="ovcp'), 1)                               # one host, none inside the card grid
        self.assertIn('<section class="ovcp on" id=ovcp data-mkeep', opened)
        self.assertNotIn(" hidden>", opened)
        self.assertIn("aria-expanded=true", opened)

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
        none = h("SESS = []; FHL = null;", "ovcpOpen(); OUT.push(OVCP.sid, txt('ovcpb'), GETS);")
        self.assertEqual(none, ["", "No session has changed files yet", []])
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

    def test_r4_ended_session_from_picker_and_kept(self):
        out = h("SESS = " + js([sess(1, state="ask", cwd="/w/app")]) + "; FHL = {ok: true, last_sid: {s01: 100, 'old-ended-1': 200}};",
                "OVCP.open = true; ovPaint(); const sel = part('ovcpsel'); OUT.push(sel.childNodes.flatMap(g => g.childNodes).map(o => [o._a.value, o.textContent]));"
                " pane()._ls.change({target: {closest: q => ({value: 'old-ended-1'})}});"
                " OUT.push(OVCP.sid, OVCP.pin, OVCP.open, GETS.slice(-1)[0]);"
                " ovcpSelect('s01', true); SESS = []; ovPaint(); OUT.push(OVCP.sid);")      # the chosen session ends: still selected
        opts, sid, pin, open_, url, kept = out
        self.assertEqual([o[0] for o in opts], ["old-ended-1", "s01"])                  # newest edit first
        self.assertIn("Ended", opts[0][1])
        self.assertNotIn("Ended", opts[1][1])
        self.assertEqual((sid, pin, open_), ("old-ended-1", True, True))               # picking keeps the layer open
        self.assertEqual(url, "/api/session/changes?sid=old-ended-1")
        self.assertEqual(kept, "s01")

    def test_r3_picker_labels_grouped_by_project_sid8_in_title(self):
        meta = {"s01": {"proj": "shop", "n": 2, "top": "cart.py", "todo": "Fix the <b>cart</b> total"},
                "old-ended-1": {"proj": "lib", "n": 3, "top": "x.py"}, "s02": {"proj": "shop", "n": 1, "top": "a.py"}}
        out = h("SESS = " + js([sess(1, state="ask", project="p01"), sess(2)]) + "; FHL = {ok: true, last_sid: {s01: 100, 'old-ended-1': 200, s02: 50, 'zz-nometa-9': 10}, sid_meta: " + js(meta) + "};"
                " function hhmm(t){ return 'T' + t; }",
                "OVCP.open = true; ovPaint(); const sel = part('ovcpsel');"
                " OUT.push(sel.childNodes.map(g => [g.nodeName, g._a.label, g.childNodes.map(o => [o._a.value, o._a.title, o.textContent])]), part('ovcph')._sh);")
        groups, raw = out
        self.assertEqual([(g[0], g[1]) for g in groups], [("OPTGROUP", "lib"), ("OPTGROUP", "shop"), ("OPTGROUP", "Unknown project")])   # newest group first
        lib, shop, unk = (g[2] for g in groups)
        self.assertEqual(lib, [["old-ended-1", "old-ende", "lib · 3 files · x.py · T200 · Ended"]])   # no To-do label: files · most-edited file
        self.assertEqual([o[0] for o in shop], ["s01", "s02"])
        self.assertEqual(shop[0][1], "s01")
        self.assertIn("shop · Fix the &lt;b>cart&lt;/b> total · T100", shop[0][2])                     # To-do label, escaped
        self.assertEqual(shop[1][2], "shop · 1 file · a.py · T50")
        self.assertEqual(unk[0][0], "zz-nometa-9")
        self.assertNotIn("<b>", raw)
        self.assertNotIn("old-ende", lib[0][2])                                                         # sid8 only in the title
        self.assertNotIn("s02", shop[1][2])
        self.assertNotRegex(CODE, r"(prompt|firstPrompt|summary|transcript)")                             # rule 1: never conversation text

    def test_r3_opener_falls_back_to_loaded_list(self):
        out = h("SESS = " + js([sess(1, state="ask", project="p01")]) + "; FHL = {ok: true, last_sid: {s01: 1}};",
                "OVCP.open = true; ovPaint(); reply('/api/session/changes', " + js(LIST) + "); await tick(); OUT.push(ovcpOpenerHtml());")
        self.assertIn(">Changes · p01 · 3 files</button>", out[0])                       # no sid_meta yet: the loaded list counts

    def test_r2_refetch_budget(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "ovcpSync(ovLive(SESS)); OVCP.open = true; ovcpTick(1000); reply('/api/session/changes', " + js(LIST) + "); await tick(); const n0 = GETS.length;"
                " ovcpTick(1000 + 14000); OUT.push(GETS.length - n0); ovcpTick(1000 + 15000); OUT.push(GETS.length - n0);"
                " reply('/api/session/changes', 'fail'); await tick(); OUT.push(OVCP.d.ok, OVCP.err);"
                " OVCP.open = false; ovcpTick(1000 + 60000); OUT.push(GETS.length - n0);")
        self.assertEqual(out, [0, 1, True, True, 1])                                    # a failed refresh keeps the last list and says so; closed = no fetch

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
        self.assertEqual(rvn, [["set", "s01", "/w/app"], ["set", "s01", "/w/app"], ["paint", "ovcpb"]])   # set before rendering, painted on #ovcpb after the write
        self.assertIn("2 comments", foot)
        self.assertIn("Request changes", foot)
        self.assertTrue(kept)                                                          # open editor: the same file is not replaced
        self.assertTrue(fresh)
        self.assertEqual(calls, [["rvOpen", "/w/p01", "s01"]])                         # 88c drawer previews and confirms; the pane sends nothing

    def test_r1_card_grid_unchanged_layer_fixed_css(self):
        self.assertIn('grid-template-columns:minmax(0,1fr) 380px;grid-template-areas:"ses pipe" "ses map" "ses sec" "ses ."', CSS)   # the grid before the pane
        self.assertIn("@media (max-width:1599px){.ovg{grid-template-columns:minmax(0,1fr) 340px}}", CSS)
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
                "OUT.push(OVCP.w, 'fold' in OVCP, OVCP.sbs, ovcpW('abc'), ovcpW(100), ovcpW(700.4), ovcpW(99999));"
                " ovcpSetW(5000, true); OUT.push(LS['sidereus.ovcp.w'], FEED.style['--ovcpw']);"
                " ovcpSetW(0, true); OUT.push('sidereus.ovcp.w' in LS, '--ovcpw' in FEED.style);"
                " ovcpOpen(); clickOn(findBy('data-ovcpa', 'sbs')); OUT.push(LS['sidereus.ovcp.sbs'], OVCP.sbs, LS['sidereus.ovcp.fold'], OVCP.open);",
                ls="LS['sidereus.ovcp.w'] = '100'; LS['sidereus.ovcp.fold'] = '1'; LS['sidereus.ovcp.sbs'] = '1';")
        self.assertEqual(out[:7], [640, False, True, 0, 640, 700, 3840])                # saved 100 → 640 min; CSS clamps to the viewport − 48px
        self.assertEqual(out[7:9], ["3840", "3840px"])
        self.assertEqual(out[9:11], [False, False])                                     # default = no property: CSS 75vw
        self.assertEqual(out[11:], ["0", False, "1", True])                             # an old fold pref is neither read nor written
        dflt = h("", "OUT.push(OVCP.w, OVCP.sbs, OVCP.open);")
        self.assertEqual(dflt, [0, False, False])                                       # default: closed, unified, 75vw


if __name__ == "__main__":
    unittest.main()
