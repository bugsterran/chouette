"""«Overview» «Changes» pane (49d-overview-changes.js · 63b-overview-changes.css · 08 morphKids data-mkeep): R1-R5.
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
const El0 = El;
El = function(tag, a){ const e = El0(tag, a); e.querySelector = s => find(e, s.replace(/^.*\./, '')); e._ls = {}; e.addEventListener = (t, f) => { e._ls[t] = f; }; e.style = {setProperty(k, v){ e.style[k] = v; }}; return e; };
FEED = El('main');
FEED.innerHTML = '<div class=ovw><div class=ovg><section class=ovses></section><section class=ovcp id=ovcp data-mkeep></section></div></div>';
var mainView = 'ov';
FHL = {ok: true, last_sid: {s01: 1, s02: 2, 'sess-0001': 1}};   // R2 auto-pick needs file-history edits; tests override it
ovPaint = function(){ ovcpSync(ovLive(SESS)); ovcpTick(Date.now()); ovcpPaint(FEED); };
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
    def test_r1_head_click_selects_into_pane_no_popup(self):
        out = h("SESS = " + js([sess(1, branch="dev", cwd="/w/app"), sess(2, cwd="/w/b")]) + ";",
                "FEED.innerHTML = '<div class=ovw><div class=ovg>' + ovSessHtml(ovLive(SESS), true) + '<section class=ovcp data-mkeep></section></div></div>';"
                " OVCP.sid = 'x'; OVCP.sid = ''; GETS = []; CALLS = [];"
                " clickOn(findBy('data-ovsid', 's02')); OUT.push(OVCP.sid, OVCP.pin, CALLS.slice(), GETS.slice());"
                " reply('/api/session/changes', " + js(LIST) + "); await tick();"
                " OUT.push(rowsOf()); reply('/api/git/diff', {ok: true, diff: 'diff --git a/src/a.py b/src/a.py' + NL + '@@ -1 +1 @@' + NL + '-x' + NL + '+y'}); await tick();"
                " OUT.push(txt('ovcpb').indexOf('+y') >= 0, OVCP.body.html.indexOf('class=\"sbs uni\" data-rvp=\"src/a.py\"') >= 0, CALLS);")
        sid, pin, calls, gets, rows, has_y, uni, calls2 = out
        self.assertEqual((sid, pin), ("s02", True))
        self.assertEqual(calls, [])                                                    # no sessOpenRow, loadDiff or popup
        self.assertEqual(gets, ["/api/session/changes?sid=s02"])
        self.assertEqual(rows[0][0], "src/a.py")
        self.assertIn("+3 −1", rows[0][2])                                         # +a −d on each changed row
        self.assertTrue(has_y and uni)                                                 # body = diffHtml (unified default) in place
        self.assertEqual(calls2, [])

    def test_r1_changes_button_selects_and_unfolds(self):
        out = h("SESS = " + js([sess(1, branch="dev", cwd="/w/app")]) + ";",
                "OVCP.fold = true; const b = {hasAttribute: k => k === 'data-ovcwd' || k === 'data-ovsid', getAttribute: () => null, dataset: {ovcwd: '/w/app', ovsid: 's01'}};"
                " ovClick({target: {closest: q => b}}); OUT.push(OVCP.sid, OVCP.fold, LS['sidereus.ovcp.fold'], CALLS);")
        self.assertEqual(out, ["s01", False, "0", []])

    def test_r1_mkeep_host_keeps_children_across_morph(self):
        out = h("", "const old = El('root'); old.innerHTML = '<div class=ovg><section class=ovses>a</section><section class=ovcp data-mkeep><div class=ovcph>KEPT</div></section></div>';"
                " const nw = El('root'); nw.innerHTML = '<div class=\"ovg ovcpf\"><section class=ovses>b</section><section class=ovcp data-mkeep aria-label=x></section></div>';"
                " morphKids(old, nw); const host = find(old, 'ovcp'); OUT.push(host.textContent, host._a['aria-label'], find(old, 'ovg')._a['class'], find(old, 'ovses').textContent);"
                " const o2 = El('root'); o2.innerHTML = '<section class=ovcp><div>X</div></section>'; const n2 = El('root'); n2.innerHTML = '<section class=ovcp></section>';"
                " morphKids(o2, n2); OUT.push(o2.textContent);")
        self.assertEqual(out, ["KEPT", "x", "ovg ovcpf", "b", ""])                       # without data-mkeep a poll empties it

    def test_r1_stale_list_and_body_replies_dropped(self):
        out = h("SESS = " + js([sess(1, state="ask"), sess(2)]) + ";",
                "ovPaint(); ovcpSelect('s02', true);"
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
                "ovPaint(); OUT.push(OVCP.sid, OVCP.pin, GETS.slice());"
                " reply('/api/session/changes', {ok: true, repos: [{root: '/w/b', proj: 'b', base: 'abc1234', kind: 'start', files: []}]}); await tick();"
                " OUT.push(txt('ovcpb'));")
        sid, pin, gets, body = out
        self.assertEqual((sid, pin), ("s02", False))                                    # needs-you card, without a click
        self.assertEqual(gets, ["/api/session/changes?sid=s02"])
        self.assertEqual(body, "No changed files since session start")
        wait = h("SESS = " + js([sess(1, state="ask")]) + "; ATTN = null;", "ovPaint(); OUT.push(OVCP.sid, GETS.slice()); ATTN = {rows: []}; ovPaint(); OUT.push(OVCP.sid);")
        self.assertEqual(wait, ["", [], "s01"])                                        # attention not loaded yet = unknown: no pick
        none = h("SESS = []; FHL = null;", "ovPaint(); OUT.push(OVCP.sid, txt('ovcpb'), GETS);")
        self.assertEqual(none, ["", "No session has changed files yet", []])
        bad = h("SESS = " + js([sess(1, state="ask")]) + ";", "ovPaint(); reply('/api/session/changes', 'fail'); await tick(); OUT.push(txt('ovcpb'));")
        self.assertEqual(bad, ["Could not load"])                                       # unknown (incl. 404), never «no files»
        cx = h("SESS = " + js([sess(1, state="ask", plat="cx")]) + ";", "ovPaint(); OUT.push(txt('ovcpb'), GETS);")
        self.assertEqual(cx, ["File history does not record this CLI", []])
        part_ = h("SESS = " + js([sess(1, state="ask")]) + ";", "ovPaint(); reply('/api/session/changes', " + js(dict(LIST, partial=True)) + "); await tick(); OUT.push(txt('ovcpl'));")
        self.assertIn("Edit history is still being read", part_[0])

    def test_r2_secret_file_never_auto_picked(self):
        d = {"ok": True, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [
            {"rel": ".env.local", "add": 1, "del": 0, "sec": True}, {"rel": "b.py", "add": 1, "del": 1}]}]}
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "ovPaint(); reply('/api/session/changes', " + js(d) + "); await tick(); OUT.push(OVCP.pick, GETS.filter(u => u.indexOf('/api/git/diff') === 0));"
                " OVCP.d.repos[0].files.pop(); OVCP.pick = null; ovcpPaint(FEED); OUT.push(OVCP.pick, txt('ovcpb'));")
        self.assertEqual(out[0], {"root": "/w/app", "rel": "b.py"})
        self.assertNotIn(".env", "".join(out[1]))
        self.assertEqual(out[2:], [None, "Select a file to show its diff"])

    def test_r2_r3_ended_session_from_picker_and_kept(self):
        out = h("SESS = " + js([sess(1, state="ask", cwd="/w/app")]) + "; FHL = {ok: true, last_sid: {s01: 100, 'old-ended-1': 200}};",
                "ovPaint(); const sel = part('ovcpsel'); OUT.push(sel.childNodes.map(o => [o._a.value, o.textContent]));"
                " pane()._ls.change({target: {closest: q => ({value: 'old-ended-1'})}});"
                " OUT.push(OVCP.sid, OVCP.pin, GETS.slice(-1)[0]);"
                " ovcpSelect('s01', true); SESS = []; ovPaint(); OUT.push(OVCP.sid);")      # the chosen session ends: still selected
        opts, sid, pin, url, kept = out
        self.assertEqual([o[0] for o in opts], ["old-ended-1", "s01"])                  # newest edit first
        self.assertIn("Ended", opts[0][1])
        self.assertNotIn("Ended", opts[1][1])
        self.assertEqual((sid, pin), ("old-ended-1", True))
        self.assertEqual(url, "/api/session/changes?sid=old-ended-1")
        self.assertEqual(kept, "s01")

    def test_r2_refetch_budget(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "ovcpSync(ovLive(SESS)); ovcpTick(1000); reply('/api/session/changes', " + js(LIST) + "); await tick(); const n0 = GETS.length;"
                " ovcpTick(1000 + 14000); OUT.push(GETS.length - n0); ovcpTick(1000 + 15000); OUT.push(GETS.length - n0);"
                " reply('/api/session/changes', 'fail'); await tick(); OUT.push(OVCP.d.ok, OVCP.err);"
                " OVCP.fold = true; ovcpTick(1000 + 60000); OUT.push(GETS.length - n0);")
        self.assertEqual(out, [0, 1, True, True, 1])                                    # a failed refresh keeps the last list and says so; folded = no fetch

    # R3 ──────────────────────────────────────────────────────────────────────
    def test_r3_list_only_from_reply_same_dimmed_last(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + "; FHL = {ok: true, files: [{p: '/w/app/other.py', rel: 'other.py'}], last_sid: {s01: 1}};",
                "ovPaint(); OUT.push(GETS[0]); reply('/api/session/changes', " + js(LIST) + "); await tick(); OUT.push(rowsOf(), OVCP.pick);")
        url, rows, pick = out
        self.assertEqual(url, "/api/session/changes?sid=s01")                           # per session
        self.assertEqual([r[0] for r in rows], ["src/a.py", "new.txt", "lib/same.py"])  # reply only; restored file last
        self.assertIn("sm", rows[2][1].split())
        self.assertIn("No net change", rows[2][2])
        self.assertEqual(pick, {"root": "/w/app", "rel": "src/a.py"})

    def test_r3_same_file_never_auto_picked_click_shows_note(self):
        d = {"ok": True, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [{"rel": "x.py", "add": 0, "del": 0, "same": True}]}]}
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "ovPaint(); reply('/api/session/changes', " + js(d) + "); await tick(); OUT.push(OVCP.pick, txt('ovcpb'));"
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
                "ovPaint(); reply('/api/session/changes', " + js(d) + "); await tick(); OUT.push(part('ovcpl')._sh);")
        self.assertNotIn("<img", out[0])
        self.assertNotIn("<p>", out[0])
        self.assertIn("a&lt;img src=x>.py", out[0])

    # R4 ──────────────────────────────────────────────────────────────────────
    def test_r4_body_url_scope_and_no_popup_classes(self):
        d = {"ok": True, "repos": [{"root": "/w/app", "proj": "app", "base": "abc1234", "kind": "start", "files": [{"rel": "src/a b.py", "add": 1, "del": 0}]},
                                   {"root": "/w/lib", "proj": "lib", "base": "", "kind": "head", "files": [{"rel": "n.txt", "add": 1, "del": 0, "untr": True}]}]}
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "ovPaint(); reply('/api/session/changes', " + js(d) + "); await tick(); OUT.push(GETS.filter(u => u.indexOf('/api/git/diff') === 0));"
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
                "ovPaint(); reply('/api/session/changes', " + js(LIST) + "); await tick();"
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
                "ovPaint(); reply('/api/session/changes', " + js(LIST) + "); await tick();"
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

    # R5 ──────────────────────────────────────────────────────────────────────
    def test_r5_css_areas_four_widths_and_nopl(self):
        self.assertIn("grid-template-columns:minmax(0,1fr) var(--ovcpw,560px) 380px", CSS)
        self.assertIn('grid-template-areas:"ses chg pipe" "ses chg map" "ses chg sec" "ses chg ."', CSS)                      # 1920: docked right of the cards
        self.assertRegex(CSS, r'@media \(max-width:1599px\)\{\s*\.ovg\{[^}]*"ses pipe" "ses map" "ses sec" "ses \." "chg chg"')  # 1440: below
        self.assertIn('"ses ses ses" "chg chg chg" "pipe map sec"', CSS)                                                       # 1100
        self.assertIn('"ses" "chg" "pipe" "map" "sec"', CSS)                                                                   # 900
        for areas in ('"ses chg map" "ses chg sec" "ses chg ."', '"ses map" "ses sec" "ses ." "chg chg"', '"ses ses" "chg chg" "map sec"', '"ses" "chg" "map" "sec"'):
            self.assertRegex(CSS, r"\.ovg\.nopl\{[^}]*grid-template-areas:" + re.escape(areas))
        self.assertIn("@media (min-width:1600px){.ovg.ovcpf{grid-template-columns:minmax(0,1fr) 32px 380px}}", CSS)        # folded strip, docked layout only
        self.assertRegex(CSS_B, r"@media \(min-width:1600px\)\{\.ovcp\{position:sticky;[^}]*height:calc\(100vh")
        self.assertRegex(CSS_B, r"@media \(max-width:1599px\)\{\.ovcp\{height:min\(70vh,720px\)\}")
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,6}\b", re.sub(r"var\([^)]*\)", "", CSS_B)), [])                       # colours only as var() fallbacks

    def test_r5_prefs_restored_clamped_and_saved(self):
        out = h("SESS = " + js([sess(1, state="ask")]) + ";",
                "OUT.push(OVCP.w, OVCP.fold, OVCP.sbs, ovcpW('abc'), ovcpW(100), ovcpW(700.4));"
                " ovcpSetW(5000, true); OUT.push(LS['sidereus.ovcp.w'], FEED.style['--ovcpw']);"
                " OVCP.fold = false; ovPaint(); clickOn(findBy('data-ovcpa', 'sbs')); OUT.push(LS['sidereus.ovcp.sbs'], OVCP.sbs);"
                " clickOn(findBy('data-ovcpa', 'fold')); OUT.push(LS['sidereus.ovcp.fold'], OVCP.fold, txt('ovcph'));",
                ls="LS['sidereus.ovcp.w'] = '5000'; LS['sidereus.ovcp.fold'] = '1'; LS['sidereus.ovcp.sbs'] = '1';")
        self.assertEqual(out[:6], [1000, True, True, 560, 360, 700])
        self.assertEqual(out[6:8], ["1000", "1000px"])
        self.assertEqual(out[8:10], ["0", False])                                       # toggled back to unified
        self.assertEqual(out[10:12], ["1", True])
        self.assertIn("Changes", out[12])
        dflt = h("", "OUT.push(OVCP.w, OVCP.fold, OVCP.sbs);")
        self.assertEqual(dflt, [560, False, False])                                     # default: open, unified, 560px

    def test_r5_fold_class_on_grid(self):
        out = h("SESS = " + js([sess(1)]) + ";", "OVCP.fold = true; const a = ovHtml(); OVCP.fold = false; OUT.push(a, ovHtml());")
        self.assertIn('<div class="ovg ovcpf">', out[0])
        self.assertIn('<div class="ovg">', out[1])
        self.assertIn("<section class=ovcp id=ovcp data-mkeep", out[1])


if __name__ == "__main__":
    unittest.main()
