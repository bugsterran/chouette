"""«Overview» «Changes» box (49e-overview-rail.js · 63-overview.css .ovgr): R1 the 77b Timeline rail panel markup over the live sessions,
R2 the same file rows as the Timeline rail, R3 a file click opens the 49d layer on that file (fallbacks: project, then the diff window),
R4 group header / «Collapse all» fold like the rail. Node harness of tests.test_overview_changes_js with the shipped 77b renderers
(getJSON, the 88e hooks and the 30-diff renderers stubbed) — no live files, clock or network."""
import os
import re
import shutil
import unittest

from tests._load import ROOT, js_all, js_fn
from tests.test_overview_changes_js import BASE, FAKE_R, SRC as SRC_D
from tests.test_overview_code_js import DOT, H2
from tests.test_overview_js import FAKE_DOM, js, sess
from tests.test_pl_now_js import run


def _src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


SRC = _src("web", "js", "49e-overview-rail.js")
CSS = _src("web", "css", "63-overview.css")
RAIL_FNS = ("tlgAge", "tlgName", "tlgSessions", "tlgSid", "tlgRepos", "tlgReposAll", "tlgNum", "tlgNoGit", "tlgRepoName", "tlgRailItemSid",
            "tlgRailSess", "tlgRailSessOf", "tlgRailWrote", "tlgRailLinks", "tlgRailRepos", "tlgRailD", "tlgRailGroups", "tlgRailEmptySt",
            "tlgRailCount", "tlgRailFile", "tlgRailSt", "tlgRailGroupHtml", "tlgRailBody", "tlgRailTree", "tlgRailBr", "tlgRailBrHtml",
            "tlgRailRepoHead", "tlgRailKeys", "tlgRailAllFolded", "tlgRailFoldSet", "tlgBaseName", "tlgRailPickHtml", "tlgRailPanelHtml", "tlgRailOpen")
# Shipped 77 baseline pieces (picker labels, warn, tooltip, set + repaint routing); tlgBase starts at 'head' unless a test sets it.
BASE_FNS = ("tlgBaseTip", "tlgBaseText", "tlgBaseLabel", "tlgBaseWarn", "tlgBaseSet", "tlgPaint")


def _rail():
    src = js_all()
    lets = "\n".join(m.group(0) for m in re.finditer(r"^let tlgRail\w+ = .*$", src, re.M))
    consts = re.search(r"^const TLG_RAIL_TRACK_MIN = .*$", src, re.M).group(0)
    base = "\n".join(re.search(p, src, re.M).group(0) for p in (r"^const TLG_BASES = .*$", r"^const TLG_KIND = .*$", r"^const TLG_PICK = .*$"))
    return (consts + "\n" + lets + "\n" + base + "\nlet tlgBase = 'head'; function tlgTarget(){ return null; }\n"
            + "\n".join(js_fn(n) for n in RAIL_FNS + BASE_FNS) + "\n")


# ⚠document.getElementById: BASE returns FEED for any id, which tlgRailFoldSet would relabel as «#tlgrfa».
HARN = r"""
function lsJson(k, d){ try{ const v = JSON.parse(k in LS ? LS[k] : 'null'); return v === null ? d : v; }catch(e){ return d; } }
document.getElementById = id => id === 'feed' ? FEED : null;
const tlgC = {}, TLG_MAX_REPOS = 30, TLG_TTL_S = 30;
let tlCurRows = [];
const NEXT = []; function tlgNextRepos(list, ttl){ NEXT.push([list.map(r => r.ck), ttl]); }
const El2 = El;
El = function(tag, a){ const e = El2(tag, a), c0 = e.closest; e.closest = q => { if(q !== '.tlgrg') return c0(q); let n = e; while(n && !(n._a && /\btlgrg\b/.test(n._a['class'] || ''))) n = n._par; return n || null; }; return e; };
"""
SPY = r"""
const SP = [];
for(const n of ['ovcpSelectFile', 'ovcpSelectRoot', 'ovcpSelect', 'tlgRailOpen']){ const f = globalThis[n]; globalThis[n] = function(){ SP.push([n].concat(Array.from(arguments).map(a => a && a.nodeType ? 'EL' : a))); return f.apply(this, arguments); }; }
const host = () => { const e = El('div'); e.innerHTML = ovgHtml(); return e; };
const by = (n, a, v) => { let r = null; (function w(m){ for(const c of m.childNodes || []){ if(c.nodeType === 1){ if(c._a[a] === v && !r) r = c; w(c); } } })(n); return r; };
const row = p => by(host(), 'data-p', p);
"""
IX = {"ok": True, "partial": False, "projects": [{"root": "/w/app", "proj": "app", "t": 900, "n": 3, "sessions": [
    {"sid": "s01", "t": 900, "n": 2, "top": "a.py"}, {"sid": "s02", "t": 800, "n": 1, "top": "a.py"}, {"sid": "s09", "t": 700, "n": 1, "top": "b.py"}]}]}
LIVE = [sess(1, cwd="/w/app", wrepos=["/w/app"]), sess(2, cwd="/w/app", wrepos=["/w/app"]),
        sess(3, cwd="/w/lib", wrepos=["/w/lib"]), sess(9, cwd="/w/other", wrepos=[])]
SECRET = "SENTINEL-agent-label-5c1e"
OPTS = [("start", "Since session start"), ("remote", "Since the default branch"), ("head", "Uncommitted"), ("upstream", "Unpushed")]
PICK_HEAD = ('<button type=button class="tlgbsel" data-tlgbase aria-haspopup=listbox aria-controls=tlgbpop aria-expanded="false"'
             ' aria-label="Changes baseline: Uncommitted" title="Changes baseline"><span class=tlgbsn>Uncommitted</span><i class=tlgbcv aria-hidden=true></i></button>')
# Popover stub for ovgPickOpen: records the list html; popIsOpen follows PO.open.
POP = ("const PO = {open: false, html: '', at: null, attrs: {}}; popIsOpen = () => PO.open; popHide = () => { PO.open = false; return true; };"
       " popGet = () => ({setAttribute(k, v){ PO.attrs[k] = v; }, set innerHTML(v){ PO.html = v; }, querySelector(){ return {focus(){}}; }});"
       " popAnchor = (p, b) => { PO.open = true; PO.at = b; return 0; };")


def _list(root, *rels):
    return {"ok": True, "partial": False, "repos": [{"root": root, "proj": os.path.basename(root.rstrip("/")), "base": "abc1234", "kind": "start",
                                                      "files": [{"rel": r, "st": "M", "add": 2, "del": 1, "t": 900 - i} for i, r in enumerate(rels)]}]}
TLGC = {
    "/w/app": {"d": {"ok": True, "branch": "dev", "files": [
        {"path": "src/a.py", "add": 3, "del": 1, "own": [{"sid": "s02", "main": False, "lab": SECRET, "agent": SECRET}, {"sid": "s01", "main": True}]},
        {"path": "b.py", "add": 1, "del": 0, "own": [{"sid": "s09", "main": True}]},
        {"path": "new.txt", "new": True, "add": 4, "del": 0, "own": [{"sid": "s01", "main": True}]}]}},
    "/w/lib": {"d": {"ok": True, "files": [
        {"path": "l.py", "add": 2, "del": 2, "own": [{"sid": "s03", "main": True}]},
        {"path": "m.py", "add": 1, "del": 1, "own": []}]}}}


def h(body, pre="", ix=True):
    return run(H2 + FAKE_DOM + DOT + BASE + FAKE_R + HARN + _rail() + SRC_D + "\n" + SRC + "\n"
               + "OVCP.ix = " + (js(IX) if ix else "null") + "; OVCP.ixAt = 1e15; let PAINTS = 0; ovPaint = function(){ PAINTS++; };\n"
               + "SESS = " + js(LIVE) + "; Object.assign(tlgC, " + js(TLGC) + ");\n" + SPY + pre
               + "\n(async () => { const OUT = []; " + body + " console.log(JSON.stringify(OUT)); })().catch(e => { console.error(e.stack); process.exit(1); });")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewRail(unittest.TestCase):
    def test_r1_rail_panel_markup_no_tree_no_labels(self):
        (html,) = h("OUT.push(ovgHtml());")
        self.assertTrue(html.startswith('<section class=ovgr aria-labelledby=ovth><div class=tlgrp>'))
        self.assertTrue(html.endswith("</div></section>"))
        self.assertIn('<b id="ovth" tabindex=-1>Changes</b><span class=tlgrhn>4</span>' + PICK_HEAD, html)
        self.assertIn('class=tlgrfa data-tlgrfa', html)
        self.assertIn('title="Files changed by the live sessions"', html)
        self.assertEqual(re.findall(r'class=tlgrg data-k="([^"]*)"', html), ["S|/w/app", "S|/w/lib"])   # same keys as the Timeline rail
        self.assertRegex(html, r'class=tlgrgh data-tlgrgf data-k="S\|/w/app"[^>]*>.*?<i class="ailg ailg-cc"></i><i class="tlp c1">p01</i>.*?<span class=tlgrbr[^>]*>.*?dev.*?<span class=tlgrgn>2 files</span>')
        self.assertIn('<div class=tlgrdir style="--d:0" title="src"><i class="ftic ftdir ftdir-open"></i>src/</div>', html)   # R1: folder icon via folderIco
        self.assertEqual(re.findall(r'class=tlgri data-tlgrf data-ck="([^"]*)" data-p="([^"]*)"', html),
                         [("/w/app", "src/a.py"), ("/w/app", "b.py"), ("/w/lib", "l.py"), ("/w/lib", "m.py")])   # untracked new.txt left out, as on the rail
        self.assertNotRegex(html, r"data-ovt|ovtr|id=tlgr[pbx]|id=tlgrfa|tlgrgp")                     # no old tree, no Timeline-only ids or grip
        self.assertNotIn(SECRET, html)                                                                  # rule 1: own[].lab / own[].agent never shown

    def test_r1_empty_line_and_tick_queues_rail_repos(self):
        out = h("OUT.push(NEXT.length); ovgTick(); OUT.push(NEXT.slice()); SESS = [" + js(sess(5, cwd="/w/none", wrepos=[])) + "]; OUT.push(ovgHtml());")
        n0, nxt, empty = out
        self.assertEqual((n0, nxt), (0, [[["/w/app", "/w/lib"], 30]]))
        self.assertIn("<div class=tlgrs>No live session changed a repository</div>", empty)

    def test_r2_same_file_rows_as_timeline_rail(self):
        rows = js([{"sess": True, "cwd": "/w/app", "proj": "p01", "items": [{"sid": "s01"}, {"sid": "s02"}]},
                   {"sess": True, "cwd": "/w/lib", "proj": "p03", "items": [{"sid": "s03"}]}])
        ov, tl = h("tlCurRows = " + rows + "; OUT.push(ovgHtml(), tlgRailPanelHtml(null, {tl: true}));")
        rx = r'<button type=button class=tlgri .*?</button>'
        self.assertEqual(re.findall(rx, ov), re.findall(rx, tl))                                       # same paths, same +a −d
        self.assertTrue(re.findall(rx, ov))
        self.assertEqual(re.search(r"<span class=tlgrhn[^>]*>(\d*)<", ov).group(1), re.search(r"<span class=tlgrhn[^>]*>(\d*)<", tl).group(1))

    def test_r3_owner_main_first_opens_layer_on_file(self):
        out = h("const r = row('src/a.py'); const P = ovgClick(r); OUT.push(GETS.slice()); reply('/api/session/changes?sid=s01', " + js(_list("/w/app", "x.py", "src/a.py")) + "); await P;"
                " OUT.push(SP, OVCP.sid, OVCP.ctx, OVCP.pick, OVCP.open, OVCP.ret === r, OVCP.retk.split(String.fromCharCode(10)), CALLS);")
        gets, sp, sid, ctx, pick, open_, ret, retk, calls = out
        self.assertEqual(gets, ["/api/session/changes?sid=s01"])                                        # the owner's list is checked first
        self.assertEqual(sp, [["ovcpSelectFile", "s01", "/w/app", "/w/app", "src/a.py", "EL"]])          # main owner, its index project
        self.assertEqual((sid, ctx, pick, open_, ret), ("s01", "/w/app", {"root": "/w/app", "rel": "src/a.py"}, True, True))
        self.assertEqual(retk, ["/w/app", "src/a.py"])
        self.assertFalse([c for c in calls if c[0] == "loadDiff"])                                     # never the diff window

    def test_r3_sid_outside_group_never_used_project_fallback(self):
        out = h("const P = ovgClick(row('b.py')); OUT.push(GETS.slice()); reply('/api/session/changes?root=', " + js(_list("/w/app", "src/a.py", "b.py")) + "); await P;"
                " OUT.push(SP, OVCP.sid, OVCP.root, OVCP.pick, OVCP.open);")
        self.assertEqual(out.pop(0), ["/api/session/changes?root=%2Fw%2Fapp"])
        sp, sid, root, pick, open_ = out
        self.assertEqual(sp, [["ovcpSelectRoot", "/w/app", "EL", {"root": "/w/app", "rel": "b.py"}]])  # s09 is live and indexed but not in the group
        self.assertEqual((sid, root, pick, open_), ("", "/w/app", {"root": "/w/app", "rel": "b.py"}, True))

    def test_r3_loaded_index_no_match_opens_diff_window(self):
        out = h("await ovgClick(row('l.py')); OUT.push(SP, OVCP.open, CALLS.filter(c => c[0] === 'loadDiff'));")
        sp, open_, diffs = out
        self.assertEqual(sp[-1][:3], ["tlgRailOpen", "/w/lib", "l.py"])                                 # s03 is not in the index, nor /w/lib
        self.assertFalse(open_)
        self.assertEqual(diffs, [["loadDiff", "/w/lib", "l.py", "work", "", "s03"]])

    def test_r3_unloaded_index_never_diff_window(self):
        out = h("await ovgClick(row('m.py')); OUT.push(SP.slice(), OVCP.open); const P = ovgClick(row('l.py')); reply('/api/session/changes?sid=s03', 'fail'); await P; OUT.push(SP.slice(), OVCP.sid, OVCP.pick, CALLS.filter(c => c[0] === 'loadDiff'));", ix=False)
        sp0, open0, sp1, sid, pick, diffs = out
        self.assertEqual((sp0, open0), ([], False))                                                    # no owner, unknown index: nothing guessed
        self.assertEqual(sp1, [["ovcpSelectFile", "s03", "", "/w/lib", "l.py", "EL"]])                 # unknown index, failed list (unknown): the owner is tried
        self.assertEqual((sid, pick, diffs), ("s03", {"root": "/w/lib", "rel": "l.py"}, []))

    def test_r3_more_row_opens_session_without_pick(self):
        many = {"ok": True, "files": [{"path": "f%02d.py" % i, "add": 1, "del": 0, "own": [{"sid": "s01", "main": True}]} for i in range(14)]}
        out = h("tlgC['/w/app'] = {d: " + js(many) + "}; const m = by(host(), 'data-tlgrm', ''); OUT.push(m._a['data-ck']); ovgClick(m); OUT.push(SP, OVCP.sid, OVCP.pref, OVCP.pick, OVCP.open);")
        ck, sp, sid, pref, pick, open_ = out
        self.assertEqual(ck, "/w/app")
        self.assertEqual(sp, [["ovcpSelect", "s01", True, "EL", "/w/app"]])
        self.assertEqual((sid, pref, pick, open_), ("s01", "/w/app", None, True))

    def test_r3_retk_round_trip_focus_returns_to_replaced_row(self):
        out = h("const paint = () => { FEED.innerHTML = '<div class=ovw>' + ovgHtml() + '<section class=ovcp id=ovcp data-mkeep hidden></section></div>'; };"
                " paint(); const r = findBy('data-p', 'src/a.py'); const P = ovgClick(r); reply('/api/session/changes?sid=s01', " + js(_list("/w/app", "src/a.py")) + "); await P; r.isConnected = false; paint();"
                " const nw = findBy('data-p', 'src/a.py'); nw.focus = () => FOCUS.push('new-row'); FOCUS = []; ovcpClose(true); OUT.push(nw !== r, FOCUS);")
        self.assertEqual(out, [True, ["new-row"]])

    def test_r3_nested_file_not_first_stays_picked_after_layer_list_lands(self):
        L = _list("/w/app", "src/checkout/Form.tsx", "src/checkout/validation/rules.ts")
        tc = {"ok": True, "files": [{"path": "src/checkout/validation/rules.ts", "add": 5, "del": 0, "own": [{"sid": "s01", "main": True}]}]}
        out = h("tlgC['/w/app'] = {d: " + js(tc) + "}; ovPaint = function(){ ovcpTick(5000); ovcpPaint(FEED); };"
                " const P = ovgClick(row('src/checkout/validation/rules.ts')); reply('/api/session/changes?sid=s01', " + js(L) + "); await P;"
                " OUT.push(OVCP.pick); reply('/api/session/changes?sid=s01', " + js(L) + "); await tick();"
                " OUT.push(OVCP.pick, ovcpCur().f.rel, rowsOf().filter(r => /\\bon\\b/.test(r[1])).map(r => r[0]), GETS.filter(u => u.indexOf('/api/git/diff') === 0));")
        pick0, pick1, cur, on, diffs = out
        R = {"root": "/w/app", "rel": "src/checkout/validation/rules.ts"}
        self.assertEqual((pick0, pick1, cur, on), (R, R, R["rel"], [R["rel"]]))                     # not the auto pick (Form.tsx, first in the list)
        self.assertEqual(diffs, ["/api/git/diff?cwd=%2Fw%2Fapp&scope=b:abc1234&path=src%2Fcheckout%2Fvalidation%2Frules.ts"])

    def test_r3_file_missing_from_every_list_opens_diff_window_not_auto_pick(self):
        out = h("const P = ovgClick(row('src/a.py')); reply('/api/session/changes?sid=s01', " + js(_list("/w/app", "x.py")) + "); await tick();"
                " reply('/api/session/changes?sid=s02', " + js(_list("/w/app", "x.py")) + "); await tick();"
                " reply('/api/session/changes?root=', " + js(_list("/w/app", "x.py")) + "); await P;"
                " OUT.push(SP.map(c => c[0]), OVCP.open, CALLS.filter(c => c[0] === 'loadDiff'));")
        sp, open_, diffs = out
        self.assertEqual((sp, open_), (["tlgRailOpen"], False))                                       # owners s01 then s02, then the project: none lists it
        self.assertEqual(diffs, [["loadDiff", "/w/app", "src/a.py", "work", "", "s01"]])

    def test_r3_failed_index_falls_back_to_diff_window(self):
        # A failed index reply is known (it lists no project): the click must still open something, not wait forever.
        out = h("await ovgClick(row('m.py')); OUT.push(SP, OVCP.open);", ix=False, pre="OVCP.ix = {ok: false};")
        sp, open_ = out
        self.assertEqual(sp[-1][:3], ["tlgRailOpen", "/w/lib", "m.py"])
        self.assertFalse(open_)

    def test_r3_late_reply_dropped_when_layer_repointed_meanwhile(self):
        # A card chip re-points the layer while the box click waits on its list: the late reply must not move it back.
        out = h("const P = ovgClick(row('src/a.py')); OVCP.open = true; OVCP.sid = 's03';"
                " reply('/api/session/changes?sid=s01', " + js(_list("/w/app", "src/a.py")) + "); await P;"
                " OUT.push(SP.filter(c => /^ovcpSelect|^tlgRailOpen/.test(c[0])), OVCP.sid);")
        self.assertEqual(out, [[], "s03"])

    def test_r3_list_root_with_trailing_slash_is_the_pick_root_and_late_click_dropped(self):
        out = h("const P1 = ovgClick(row('src/a.py')); const P2 = ovgClick(row('b.py'));"
                " reply('/api/session/changes?sid=s01', " + js(_list("/w/app/", "src/a.py")) + "); await P1; OUT.push(SP.slice());"
                " reply('/api/session/changes?root=', " + js(_list("/w/app/", "b.py")) + "); await P2; OUT.push(SP, OVCP.pick);")
        self.assertEqual(out, [[], [["ovcpSelectRoot", "/w/app", "EL", {"root": "/w/app/", "rel": "b.py"}]], {"root": "/w/app/", "rel": "b.py"}])

    def test_r4_header_and_collapse_all_fold_and_repaint(self):
        out = h("const hd = () => by(host(), 'data-tlgrgf', '') && Array.from(host().childNodes[0].childNodes[0].childNodes[1].childNodes).map(c => c._a['class']);"
                " const g = by(host(), 'data-k', 'S|/w/app'); const gh = by(g, 'data-tlgrgf', '');"
                " ovgClick(gh); OUT.push(PAINTS, tlgRailFold.slice(), LS['chouette.tlgRailFold'], hd());"
                " ovgClick(gh); OUT.push(PAINTS, tlgRailFold.slice(), hd());"
                " const fa = () => by(host(), 'data-tlgrfa', ''); ovgClick(fa()); OUT.push(PAINTS, tlgRailFold.slice(), fa().textContent, hd());"
                " ovgClick(fa()); OUT.push(PAINTS, tlgRailFold.slice(), fa().textContent);")
        p1, f1, saved, cls1, p2, f2, cls2, p3, f3, lab3, cls3, p4, f4, lab4 = out
        self.assertEqual((p1, f1, saved), (1, ["S|/w/app"], '["S|/w/app"]'))                        # shared pref with the Timeline rail
        self.assertEqual(cls1, ["tlgrg tlgrgz", "tlgrg"])
        self.assertEqual((p2, f2, cls2), (2, [], ["tlgrg", "tlgrg"]))
        self.assertEqual((p3, f3, lab3, cls3), (3, ["S|/w/app", "S|/w/lib"], "Expand all", ["tlgrg tlgrgz", "tlgrg tlgrgz"]))
        self.assertEqual((p4, f4, lab4), (4, [], "Collapse all"))

    def test_49d_keep_list_and_select_root_pick(self):
        keep = re.search(r"const OVCP_KEEP = '([^']*)'", SRC_D).group(1)
        self.assertIn(".ovw .ovgr", keep)                                                              # a box click never closes the layer
        self.assertNotIn(".ovtr", keep)
        out = h("ovcpSelectRoot('/w/app', null, {root: '/w/app', rel: 'b.py'}); OUT.push(OVCP.root, OVCP.pick); ovcpSelectRoot('/w/app', null); OUT.push(OVCP.pick);")
        self.assertEqual(out, ["/w/app", {"root": "/w/app", "rel": "b.py"}, {"root": "/w/app", "rel": "b.py"}])   # no pick: the current one stays

    def test_r1_baseline_picker_themed_list_order_current_and_auto_display_only(self):
        out = h(POP + " OUT.push(ovgHtml()); ovgPickOpen('BTN'); OUT.push(PO.html, PO.attrs, PO.at);"
                " PO.open = false; tlgBase = 'auto'; OUT.push(ovgHtml()); ovgPickOpen('BTN'); OUT.push(PO.html);")
        h0, lst, attrs, at, h1, lst1 = out
        self.assertNotIn("<select", h0)                                                                # never the browser's own list
        self.assertRegex(h0, r'<button type=button class="tlgbsel" data-tlgbase [^>]*><span class=tlgbsn>Uncommitted</span>')
        row = r'<button type=button class="tlgbo( on)?" role=option aria-selected="(true|false)" data-tlgbv="([^"]*)"><span class=tlgbol>([^<]*)</span><span class=tlgboh>[^<]+</span></button>'
        rows = re.findall(row, lst)
        self.assertEqual([(v, lab) for _, _, v, lab in rows], OPTS)                                    # 4 choices, this order, each with a hint
        self.assertEqual([v for on, sel, v, _ in rows if on and sel == "true"], ["head"])              # current one checked
        self.assertEqual((attrs.get("role"), at), ("listbox", "BTN"))
        self.assertIn("<span class=tlgbsn>Auto</span>", h1)                                            # «Auto» shows on the button only
        self.assertEqual([v for _, _, v, _ in re.findall(row, lst1)], [v for v, _ in OPTS])            # never a choice in the list
        self.assertNotIn(" on", "".join(on for on, _, _, _ in re.findall(row, lst1)))

    def test_r2_pick_clears_replies_shows_not_fetched_and_refetches_at_once(self):
        out = h(POP + " ovPaint = function(){ PAINTS++; ovgTick(); };"
                " const ev = (v, inPop) => ({target: {closest: q => inPop && /#tlgbpop \\[data-tlgbv\\]/.test(q) ? {getAttribute: () => v} : null}});"
                " ovgPickClick(ev('start', false)); OUT.push(tlgBase, PAINTS); ovgPickClick(ev('head', true)); OUT.push(tlgBase, PAINTS);"
                " ovgPickClick(ev('start', true)); OUT.push(tlgBase, LS['chouette.tlgbase'], Object.keys(tlgC), PAINTS, NEXT.slice(), ovgHtml());"
                " ovgBase('auto'); ovgBase('<x>'); OUT.push(tlgBase, PO.open);")
        b0, p0, b1, p1, base, saved, keys, paints, nxt, html, b2, open_ = out
        self.assertEqual((b0, p0), ("head", 0))                                                       # a click outside the list does nothing
        self.assertEqual((b1, p1), ("head", 0))                                                       # the current choice only closes, no refetch
        self.assertEqual((base, saved, keys, paints), ("start", "start", [], 1))                       # shared setting, every reply dropped
        self.assertEqual(nxt, [[["/w/app", "/w/lib"], 30]])                                            # the repaint queues the first refetch
        self.assertIn("<span class=tlgrhn></span>", html)                                              # unknown count, not 0 and not the old 4
        self.assertIn("<div class=tlgrs>Not fetched yet</div>", html)
        self.assertNotIn("src/a.py", html)
        self.assertIn("<span class=tlgbsn>Since session start</span>", html)
        self.assertEqual((b2, open_), ("start", False))                                                # auto / unknown values refused; list closed

    def test_r3_picker_warns_when_a_listed_repo_fell_back(self):
        out = h("OUT.push(ovgHtml());"
                " tlgC['/w/lib'].d.baseKind = 'head'; tlgC['/w/lib'].d.baseMode = 'remote'; OUT.push(ovgHtml());"
                " tlgC['/w/lib'].d = null; tlgC['/w/app'].d = {ok: false, noRemote: true}; OUT.push(ovgHtml());"
                " const ds = [null, {ok: false, noRemote: true}, {ok: true}, {ok: true, baseKind: 'head', baseMode: 'head'}, {ok: true, baseKind: 'head', baseMode: 'remote'},"
                " {ok: true, baseKind: 'start', noRemote: true}, {ok: true, baseKind: 'head'}, {ok: true, baseKind: 'branch', baseMode: 'remote'}];"
                " OUT.push(ds.map(d => [tlgBaseWarn(d), /tlgbkw/.test(tlgBaseLabel(d))]));")
        ok, warn, unknown, parity = out
        sel = lambda x: re.search(r'<button type=button class="tlgbsel[^>]*>', x).group(0)
        self.assertIn('class="tlgbsel"', sel(ok))
        self.assertIn('class="tlgbsel tlgbkw"', sel(warn))
        self.assertIn('title="Changes baseline\nlib: Compared with: uncommitted changes\nNo such baseline here — showing uncommitted changes"', sel(warn))
        self.assertIn('class="tlgbsel" ', sel(unknown))                                                # no reply / failed reply: no guessed warning
        self.assertTrue(all(a == b for a, b in parity), parity)                                       # same predicate as the Timeline chip badge
        self.assertEqual([a for a, _ in parity], [False, False, False, False, True, True, False, False])

    def test_r4_picker_css_wraps_header_and_never_clips(self):
        self.assertIn(".ovgr .tlgrh{flex-wrap:wrap;row-gap:4px}", CSS)
        self.assertRegex(CSS, r"\.tlgbsel\{display:inline-flex;align-items:center;gap:5px;flex:0 1 auto;max-width:100%;min-width:0;")
        self.assertIn(".tlgbsn{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}", CSS)   # long label shrinks, never clips the button

    def test_css_box_fills_slot_panel_in_flow(self):
        self.assertIn(".ovgr{display:flex;flex-direction:column;min-width:0;min-height:240px}", CSS)
        self.assertIn(".ovgr>.tlgrp{position:relative;inset:auto;flex:1 1 auto;min-height:0}", CSS)   # 22b's absolute inset:0 would collapse it


if __name__ == "__main__":
    unittest.main()
