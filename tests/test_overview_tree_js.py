"""«Overview» «Changes» tree (49e-overview-tree.js · 63c-overview-tree.css): R3 project → live session → files without a click,
R4 «View diff» opens the 49d layer on that file and Esc returns focus to the row. Node harness of tests.test_overview_changes_js
(getJSON, the 88e hooks and the renderers stubbed) — no live files, clock or network."""
import os
import re
import shutil
import unittest

from tests._load import ROOT
from tests.test_overview_changes_js import BASE, FAKE_R, IX, LIST, SRC as SRC_D
from tests.test_overview_code_js import DOT, H2
from tests.test_overview_js import FAKE_DOM, SECRET, js, sess
from tests.test_pl_now_js import run


def _src(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


SRC = _src("web", "js", "49e-overview-tree.js")
CODE = re.sub(r"(?m)^\s*//.*$|\s//\s.*$", "", SRC)
CSS = _src("web", "css", "63c-overview-tree.css")
# Tree rows as tuples: P project · E ended-only row · S session · H repo sub-header · D folder · F file · M «+N more» · N note.
ROWS = r"""
const ovtRowsOf = h => { const e = El('div'); e.innerHTML = h; const o = []; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType !== 1) continue; const k = c._a['class'] || '', a = c._a;
  if(/\bovtre\b/.test(k)) o.push(['E', a['data-ovtj'], c.textContent]); else if(/\bovtrj\b/.test(k)) o.push(['P', a['data-ovtj'], c.textContent]);
  else if(/\bovtrs\b/.test(k)) o.push(['S', a['data-ovts'], a['data-ovtc'], c.textContent]); else if(/\bovtrh\b/.test(k)) o.push(['H', c.textContent]);
  else if(/\bovtrd\b/.test(k)) o.push(['D', c.textContent, a.style]); else if(/\bovtri\b/.test(k)) o.push(['F', a['data-ovtf'], c.textContent, k, a.style]);
  else if(/\bovtrmo\b/.test(k)) o.push(['M', a['data-ovtm'], c.textContent]); else if(/\bovtrn\b/.test(k)) o.push(['N', c.textContent]); else w(c); } })(e); return o; };
const tree = () => ovtRowsOf(ovtHtml(ovLive(SESS)));
const ovtEl = (a, v) => { const e = El('div'); e.innerHTML = ovtHtml(ovLive(SESS)); let r = null; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1){ if(c._a[a] === v && !r) r = c; w(c); } } })(e); return r; };
const fold = z => ovtClick(ovtEl('data-ovtz', z));
const carets = () => { const o = {}; ovtHtml(ovLive(SESS)).replace(/class=ovtrk data-ovtz="([^"]*)" aria-expanded="(true|false)"/g, (m, z, x) => { o[z] = x === 'true'; }); return o; };
const faLab = () => { const m = /<button type=button class=ovtrfa data-ovtz="\*">([^<]*)<\/button>/.exec(ovtHtml(ovLive(SESS))); return m ? m[1] : null; };
"""
# Fold prefs live in the harness LS object (no live prefs); boot code runs before 49e reads them at load.
LSJSON = "function lsJson(k, d){ try{ const v = JSON.parse(k in LS ? LS[k] : 'null'); return v === null ? d : v; }catch(e){ return d; } }\n"
# s01 is in two members of the /w/app group (main + worktree): one row. /w/plain and /w/gone hold ended sessions only.
IXT = {"ok": True, "partial": False, "projects": [
    {"root": "/w/app/.claude/worktrees/wt-a", "proj": "app", "t": 900, "n": 2, "main": "/w/app", "mproj": "app", "sessions": [
        {"sid": "s01", "t": 900, "n": 3, "top": "a.py"}, {"sid": "sess-old1", "t": 890, "n": 1, "top": "o.py"}]},
    {"root": "/w/plain", "proj": "plain", "t": 850, "n": 1, "sessions": [{"sid": "sess-p1", "t": 850, "n": 1, "top": "p.py"}]},
    {"root": "/w/app", "proj": "app", "t": 800, "n": 3, "main": "/w/app", "mproj": "app", "sessions": [
        {"sid": "s01", "t": 800, "n": 3, "top": "a.py"}, {"sid": "s02", "t": 700, "n": 2, "top": "b.py", "todo": "Fix <b>cart</b>"}]},
    {"root": "/w/lib", "proj": "lib", "t": 600, "n": 1, "sessions": [{"sid": "s03", "t": 600, "n": 1, "top": "l.py"}]},
    {"root": "/w/gone", "proj": "gone", "t": 500, "n": 1, "sessions": [{"sid": "sess-g1", "t": 500, "n": 1, "top": "g.py"}]}]}
LIVE = [sess(1, state="ask"), sess(2), sess(3), sess(4)]


def h(pre, body, boot=""):
    """H2 + the 49d harness + 49e; ovPaint only counts (tests call ovtTick with their own clock). boot runs before 49e loads (a reload)."""
    return run(H2 + FAKE_DOM + DOT + BASE + FAKE_R + "\n" + LSJSON + boot + "\n" + SRC_D + "\n" + SRC + "\nOVCP.ix = " + js(IXT) + "; OVCP.ixAt = 1e15; let PAINTS = 0; ovPaint = function(){ PAINTS++; };\n"
               + ROWS + "SESS = " + js(LIVE) + ";\n" + pre
               + "\n(async () => { const OUT = []; " + body + " console.log(JSON.stringify(OUT)); })().catch(e => { console.error(e.stack); process.exit(1); });")


def _repo(root, rels, **kw):
    r = {"root": root, "proj": os.path.basename(root), "base": "abc1234", "kind": "start", "files": [dict({"rel": p, "st": "M", "add": 2, "del": 1, "t": 1}) for p in rels]}
    r.update(kw)
    return r


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewTree(unittest.TestCase):
    # R3 ──────────────────────────────────────────────────────────────────────
    def test_r3_groups_live_only_ended_row_unknown_states(self):
        out = h("", "OVCP.ix = null; OUT.push(tree()); OVCP.ix = {ok: false}; OUT.push(tree()); OVCP.ix = " + js(IXT) + "; OUT.push(tree(), ovtHtml(ovLive(SESS)));"
                    " ovtTick(1000); reply('/api/session/changes?sid=s01', 'fail'); await tick(); OUT.push(tree());")
        load, err, t0, raw, t1 = out
        self.assertEqual(load, [["N", "Loading…"]])                                     # unknown index: never «no changes»
        self.assertEqual(err, [["N", "Could not load the changes"]])
        self.assertEqual([r[:2] for r in t0 if r[0] in "PSE"], [["P", "/w/app"], ["S", "s01"], ["S", "s02"], ["P", "/w/lib"], ["S", "s03"], ["E", "/w/plain"]])
        S = {r[1]: r for r in t0 if r[0] == "S"}
        self.assertEqual(S["s01"][2], "/w/app")                                          # in two members of the group: one row, ctx = the first that lists it
        self.assertEqual(S["s02"][3], "Fix &lt;b>cart&lt;/b>2 files")                   # To-do label (escaped) + index count
        self.assertNotIn("sess-old1", repr(t0))                                          # ended sessions are not rows
        self.assertNotIn("s04", repr(t0))                                                # live but no edits in the index
        self.assertEqual([r for r in t0 if r[0] == "E"], [["E", "/w/plain", "2 projects with ended sessions only"]])   # closing row, opens the newest
        self.assertEqual(t0[-1][0], "E")
        self.assertEqual([r for r in t0 if r[0] == "N"], [["N", "Loading…"]] * 3)          # no reply yet: «Loading…» under each session
        self.assertRegex(raw, r'^<section class=ovtr aria-labelledby=ovth><div class=ovtrhd><h3 class=ovh id=ovth tabindex=-1 [^>]*>Changes</h3>'
                              r'<button type=button class=ovtrfa data-ovtz="\*">Collapse all</button></div><div class=ovtrb>')
        self.assertIn(["N", "Could not load the changes"], t1)                         # a failure is unknown, never «No changed files»
        for t in (load, err, t0, t1):
            self.assertNotRegex(repr(t), r"No changed files|No changes")

    def test_r3_folder_tree_caps_escape_no_msg(self):
        rels = ["src/deep/x/one.py", "src/deep/x/two.py", "top.md", "docs/<img src=x onerror=1>.md"] + ["f%d.py" % i for i in range(8)]
        d = {"ok": True, "msg": SECRET, "repos": [_repo("/w/app", rels, msg=SECRET)]}
        d["repos"][0]["files"][2]["msg"] = SECRET
        out = h("", "ovtTick(1000); reply('/api/session/changes?sid=s01', " + js(d) + "); await tick(); OUT.push(tree(), ovtHtml(ovLive(SESS)), PAINTS);")
        t, raw, paints = out
        s01 = t[[r[:2] for r in t].index(["S", "s01"]) + 1:[r[:2] for r in t].index(["S", "s02"])]
        self.assertEqual([r[:2] if r[0] != "D" else ["D", r[1], r[2]] for r in s01], [
            ["D", "src/deep/x/", "--d:0"], ["F", "src/deep/x/one.py"], ["F", "src/deep/x/two.py"],   # a one-folder chain is one «a/b» row; folders first
            ["D", "docs/", "--d:0"], ["F", "docs/&lt;img src=x onerror=1>.md"],   # the fake DOM keeps entities
            ["F", "top.md"], ["F", "f0.py"], ["F", "f1.py"], ["F", "f2.py"], ["F", "f3.py"],
            ["M", "s01"]])
        F = {r[1]: r for r in s01 if r[0] == "F"}
        self.assertEqual(F["src/deep/x/one.py"][2:], ["one.py+2 −1View diff", "ovtri", "--d:1"])   # name · +N −M · «View diff»
        self.assertEqual(F["top.md"][4], "--d:0")
        self.assertEqual(s01[-1][2], "+4 more")                                          # OVT_FILE_MAX = 8, the rest counted
        self.assertEqual(paints, 1)                                                      # a landed reply repaints once
        self.assertNotIn("<img", raw)
        self.assertIn("&lt;img src=x onerror=1>.md", raw)
        self.assertNotIn(SECRET, raw)                                                    # rule 1: never a reply's other fields
        self.assertNotRegex(CODE, r"\.(msg|body|text|reply|task|prompt)\b")

    def test_r3_repo_subheads_quiet_rows_session_cap(self):
        d = {"ok": True, "repos": [_repo("/w/app", ["m.py"]), _repo("/w/app/.claude/worktrees/wt-a", ["w.py"]), _repo("/w/other", ["o.py"])]}
        d["repos"][0]["files"].append({"rel": "same.py", "st": "M", "add": 0, "del": 0, "same": True})
        d["repos"][0]["files"].append({"rel": ".env", "st": "M", "add": 1, "del": 0, "sec": True})
        many = [sess(i) for i in range(1, 11)]
        ix = {"ok": True, "projects": [{"root": "/w/big", "proj": "big", "t": 9, "n": 10, "sessions": [{"sid": "s%02d" % i, "t": 100 - i, "n": 1, "top": "x"} for i in range(1, 11)]}]}
        out = h("", "ovtTick(1000); reply('/api/session/changes?sid=s01', " + js(d) + "); await tick(); OUT.push(tree());"
                    " SESS = " + js(many) + "; OVCP.ix = " + js(ix) + "; OUT.push(tree()); GETS = [];"
                    " for(let i = 0; i < 12; i++){ ovtTick(2000); if(PEND.length) reply('/api/session/changes', {ok: true, repos: []}); await tick(); } OUT.push(GETS.slice(), tree());")
        t, capped, gets, after = out
        s01 = t[[r[:2] for r in t].index(["S", "s01"]) + 1:[r[:2] for r in t].index(["S", "s02"])]
        self.assertEqual([r[:2] for r in s01], [["H", "app"], ["F", "m.py"], ["F", ".env"], ["F", "same.py"], ["H", "wt-a"], ["F", "w.py"]])   # 2+ repos: sub-headers; /w/other is not this project
        F = {r[1]: r for r in s01 if r[0] == "F"}
        self.assertEqual(F["same.py"][3], "ovtri sm")                                    # restored: dimmed, no count
        self.assertIn("No net change", F["same.py"][2])
        self.assertEqual(F[".env"][3], "ovtri sec")
        self.assertEqual([r[1] for r in capped if r[0] == "S"], ["s%02d" % i for i in range(1, 11)])   # every live session keeps its row
        self.assertEqual(len([r for r in capped if r[0] == "N"]), 8)                      # OVT_SESS_MAX = 8 list files; s09, s10 the row only
        self.assertEqual(gets, ["/api/session/changes?sid=s%02d" % i for i in range(1, 9)])
        self.assertEqual(len([r for r in after if r[1] == "No changed files since session start"]), 8)   # an ok empty reply is the only «no files»

    def test_r3_fetch_budget_refetch_late_and_ended(self):
        L2 = {"ok": True, "repos": [_repo("/w/app", ["b.py"])]}
        out = h("", "const n = () => GETS.filter(u => u.indexOf('/api/session/changes?sid=') === 0);"
                    " ovtTick(1000); ovtTick(1000); OUT.push(n());"                                                  # one request in flight
                    " reply('/api/session/changes?sid=s01', " + js(LIST) + "); await tick(); ovtTick(1000); reply('/api/session/changes?sid=s02', " + js(L2) + "); await tick();"
                    " ovtTick(1000); reply('/api/session/changes?sid=s03', {ok: true, repos: []}); await tick(); GETS = []; ovtTick(2000); OUT.push(n());"   # all fresh: nothing
                    " ovtTick(1000 + 119999); OUT.push(n()); ovtTick(1000 + 120000); OUT.push(n()); reply('/api/session/changes?sid=s01', " + js(LIST) + "); await tick();"
                    " GETS = []; OVCP.ix.projects[2].sessions[1].n = 3; ovtTick(5000); OUT.push(n());"                 # index n changed: refetch now
                    " reply('/api/session/changes?sid=s02', 'fail'); await tick(); OUT.push(OVT.d.s02.err, tree().filter(r => r[0] !== 'P' && r[0] !== 'E'));"
                    " GETS = []; OVCP.ix.projects[3].sessions[0].t = 601; ovtTick(6000); OUT.push(n()); SESS = SESS.filter(x => x.sid !== 's03'); ovtTick(6000);"
                    " reply('/api/session/changes?sid=s03', " + js(LIST) + "); await tick(); OUT.push(Object.keys(OVT.d).sort(), OVT.busy, tree().map(r => r[1]));")
        first, fresh, before, due, changed, err, kept, t_ch, keys, busy, ended = out
        self.assertEqual(first, ["/api/session/changes?sid=s01"])
        self.assertEqual((fresh, before), ([], []))
        self.assertEqual(due, ["/api/session/changes?sid=s01"])                          # ≥ OVT_TTL (120 s): one session per tick
        self.assertEqual(changed, ["/api/session/changes?sid=s02"])
        self.assertTrue(err)
        s02 = kept[[r[:2] for r in kept].index(["S", "s02"]) + 1:[r[:2] for r in kept].index(["S", "s03"])]
        self.assertEqual(s02[0], ["N", "Could not load the changes"])                    # a failed refresh says so and keeps the last good list
        self.assertEqual(s02[1][:2], ["F", "b.py"])
        self.assertEqual(t_ch, ["/api/session/changes?sid=s03"])                          # index t changed
        self.assertEqual(keys, ["s01", "s02"])                                           # ended: entry dropped, its late reply discarded
        self.assertEqual(busy, "")
        self.assertNotIn("s03", ended)

    # R4 ──────────────────────────────────────────────────────────────────────
    def test_r4_view_diff_opens_layer_on_that_file_esc_returns_focus(self):
        L = {"ok": True, "repos": [_repo("/w/app", ["src/a.py", "new.txt"])]}
        L["repos"][0]["files"][1]["untr"] = True
        out = h("SESS = " + js([sess(1, state="ask")]) + "; OVCP.ix = " + js(IX) + ";",
                "const paint = () => { FEED.innerHTML = '<div class=ovw>' + ovtHtml(ovLive(SESS)) + '<section class=ovcp id=ovcp data-mkeep hidden></section></div>'; };"
                " ovtTick(1000); reply('/api/session/changes?sid=s01', " + js(L) + "); await tick(); paint(); GETS = [];"
                " ovPaint = function(){ ovcpSync(ovLive(SESS)); ovcpTick(5000); ovcpPaint(FEED); };"
                " const row = findBy('data-ovtf', 'new.txt'); ovtClick(row);"
                " OUT.push(OVCP.sid, OVCP.ctx, OVCP.pick, OVCP.open, OVCP.ret === row, OVCP.retk === row.getAttribute('data-ovtk'), OVCP.retk.split(String.fromCharCode(10)), GETS.slice());"
                " reply('/api/session/changes?sid=s01', " + js(L) + "); await tick(); OUT.push(GETS.filter(u => u.indexOf('/api/git/diff') === 0), OVCP.pick);"
                " FOCUS = []; ovcpDocKey(esc_('Escape')); OUT.push(OVCP.open, FOCUS.slice());"
                " ovtClick(findBy('data-ovtf', 'new.txt')); row.isConnected = false; paint(); const nw = findBy('data-ovtf', 'new.txt'); nw.focus = () => FOCUS.push('new-row');"
                " FOCUS = []; ovcpDocKey(esc_('Escape')); OUT.push(nw !== row, FOCUS.slice());")
        sid, ctx, pick, open_, ret, retk, parts, gets, diffs, pick2, open2, focus, replaced, focus2 = out
        self.assertEqual((sid, ctx, pick, open_, ret, retk), ("s01", "/w/app", {"root": "/w/app", "rel": "new.txt"}, True, True, True))
        self.assertEqual(parts, ["s01", "/w/app", "new.txt"])
        self.assertEqual(gets, ["/api/session/changes?sid=s01"])                         # the layer's own list for that session
        self.assertEqual(diffs, ["/api/git/diff?cwd=%2Fw%2Fapp&scope=b:abc1234&path=new.txt&new=new.txt"])   # that file, not the auto pick (src/a.py)
        self.assertEqual(pick2, {"root": "/w/app", "rel": "new.txt"})
        self.assertEqual((open2, focus), (False, ["ovtri"]))                             # Esc: focus back on the row
        self.assertTrue(replaced)
        self.assertEqual(focus2, ["new-row"])                                            # the row a repaint replaced: its data-ovtk match

    def test_r4_view_diff_drops_stale_list_of_same_session(self):
        old = {"ok": True, "repos": [_repo("/w/app", ["src/a.py"])]}
        new = {"ok": True, "repos": [_repo("/w/app", ["src/a.py", "b.py"])]}
        out = h("SESS = " + js([sess(1, state="ask")]) + "; OVCP.ix = " + js(IX) + ";",
                "ovPaint = function(){ ovcpSync(ovLive(SESS)); ovcpTick(5000); ovcpPaint(FEED); };"
                " const on = () => { let r = null; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1){ if(/\\bovcpi\\b/.test(c._a['class'] || '') && /\\bon\\b/.test(c._a['class']) && !r) r = c._a['data-ovcpp']; w(c); } } })(find(FEED, 'ovcp')); return r; };"
                " const diffs = () => GETS.filter(u => u.indexOf('/api/git/diff') === 0);"
                " ovcpSelect('s01', true, El('button', {class: 'ovdf'})); reply('/api/session/changes?sid=s01', " + js(old) + "); await tick(); ovcpClose(false);"   # layer seen and closed: the old list stays
                " ovtTick(1000); reply('/api/session/changes?sid=s01', " + js(new) + "); await tick();"
                " FEED.innerHTML = '<div class=ovw>' + ovtHtml(ovLive(SESS)) + '<section class=ovcp id=ovcp data-mkeep hidden></section></div>'; GETS = [];"
                " ovtClick(findBy('data-ovtf', 'b.py')); OUT.push(OVCP.pick, OVCP.d, diffs());"
                " reply('/api/session/changes?sid=s01', " + js(new) + "); await tick(); OUT.push(diffs(), on(), OVCP.pick);"
                " ovcpClose(false); OVCP.d = " + js(old) + "; OVCP.at = 0; OVCP.open = true; ovcpTick(9000); OVCP.open = false; GETS = [];"   # a refresh in flight with the old list
                " ovtClick(findBy('data-ovtf', 'b.py')); reply('/api/session/changes?sid=s01', " + js(old) + "); await tick(); OUT.push(OVCP.pick, OVCP.d);"
                " reply('/api/session/changes?sid=s01', " + js(new) + "); await tick(); OUT.push(diffs(), on());")
        pick0, d0, diff0, diff1, on1, pick1, pick2, d2, diff3, on3 = out
        B = {"root": "/w/app", "rel": "b.py"}
        self.assertEqual((pick0, d0, diff0), (B, None, []))                           # stale list dropped: no auto pick from it
        self.assertEqual(diff1, ["/api/git/diff?cwd=%2Fw%2Fapp&scope=b:abc1234&path=b.py"])   # the clicked file, not src/a.py
        self.assertEqual((on1, pick1), ("b.py", B))
        self.assertEqual((pick2, d2), (B, None))                                      # the in-flight old reply is ignored
        self.assertNotIn("path=src", "".join(diff3))                                  # b.py's body is cached; src/a.py is never requested
        self.assertEqual(on3, "b.py")

    def test_r4_session_more_project_and_ended_rows(self):
        big = {"ok": True, "repos": [_repo("/w/app", ["f%d.py" % i for i in range(10)])]}
        out = h("", "ovtTick(1000); reply('/api/session/changes?sid=s01', " + js(big) + "); await tick();"
                    " const host = El('div'); host.innerHTML = ovtHtml(ovLive(SESS)); const by = (a, v) => { let r = null; (function w(n){ for(const c of n.childNodes || []){ if(c.nodeType === 1){ if(c._a[a] === v && !r) r = c; w(c); } } })(host); return r; };"
                    " const go = el => { ovcpClose(false); ovtClick(el); return [OVCP.sid, OVCP.root, OVCP.ctx, OVCP.pref, OVCP.open, OVCP.ret === el]; };"
                    " OUT.push(go(by('data-ovts', 's02')), go(by('data-ovtm', 's01')), go(by('data-ovtj', '/w/lib')), go(by('data-ovtj', '/w/plain')));")
        sess_, more, proj, ended = out
        self.assertEqual(sess_, ["s02", "", "/w/app", "/w/app", True, True])             # session row: that session, its project's repo first
        self.assertEqual(more, ["s01", "", "/w/app", "/w/app", True, True])               # «+N more» opens that session
        self.assertEqual(proj, ["", "/w/lib", "/w/lib", "", True, True])                  # project row: project selection
        self.assertEqual(ended, ["", "/w/plain", "/w/plain", "", True, True])             # ended-only row: the newest such project

    # Fold (R1-R4 of the fold change) ─────────────────────────────────────────
    def test_r1_fold_caret_hides_children_keeps_count(self):
        d = {"ok": True, "repos": [_repo("/w/app", ["a.py", "src/b.py"])]}
        many = [sess(i) for i in range(1, 11)]
        ix = {"ok": True, "projects": [{"root": "/w/big", "proj": "big", "t": 9, "n": 10, "sessions": [{"sid": "s%02d" % i, "t": 100 - i, "n": 1, "top": "x"} for i in range(1, 11)]}]}
        out = h("", "ovtTick(1000); reply('/api/session/changes?sid=s01', " + js(d) + "); await tick(); OUT.push(carets(), tree());"
                    " fold('s:s01'); OUT.push(carets(), tree(), PAINTS); fold('j:/w/app'); OUT.push(carets(), tree());"
                    " fold('j:/w/app'); fold('s:s01'); OUT.push(tree());"
                    " SESS = " + js(many) + "; OVCP.ix = " + js(ix) + "; fold('s:s01'); OUT.push(carets(), tree());")
        c0, t0, c1, t1, paints, c2, t2, t3, c4, t4 = out
        self.assertEqual(c0, {"j:/w/app": True, "s:s01": True, "s:s02": True, "j:/w/lib": True, "s:s03": True})   # default: all expanded, no caret on the ended row
        S = lambda t, s: next(r for r in t if r[:2] == ["S", s])
        idx = lambda t, s: [r[:2] for r in t].index(["S", s])
        self.assertEqual([r[0] for r in t0[idx(t0, "s01") + 1:idx(t0, "s02")]], ["D", "F", "F"])
        self.assertFalse(c1["s:s01"])
        self.assertEqual(t1[idx(t1, "s01") + 1][:2], ["S", "s02"])                        # folded session: its files are gone
        self.assertEqual(S(t1, "s01")[3].count("3 files"), 1)                             # ...and it keeps its count (in the label: no To-do), once
        self.assertEqual(S(t1, "s02")[3], "Fix &lt;b>cart&lt;/b>2 files")                 # a To-do label keeps .ovtrm
        self.assertEqual(paints, 2)                                                        # the landed reply, then one repaint per fold
        self.assertFalse(c2["j:/w/app"])
        self.assertNotIn("s:s01", c2)
        self.assertEqual([r[:2] for r in t2 if r[0] in "PSE"], [["P", "/w/app"], ["P", "/w/lib"], ["S", "s03"], ["E", "/w/plain"]])   # folded project: no session rows
        self.assertEqual(next(r for r in t2 if r[0] == "P")[2], "app5 files")             # ...its file count stays
        self.assertIn(["F", "a.py"], [r[:2] for r in t3])                                 # unfolded: the cached files are back
        N = [r for r in t4 if r[0] in "SN"]
        listed = [N[i][1] for i in range(len(N) - 1) if N[i][0] == "S" and N[i + 1][0] == "N"]
        self.assertEqual(listed, ["s%02d" % i for i in range(2, 9)])                      # OVT_SESS_MAX counts in tree order: folded s01 frees no slot
        self.assertNotIn("s:s09", c4)                                                      # a row-only session has nothing to fold

    def test_r2_collapse_all_expand_all_label_flips(self):
        out = h("", "OUT.push(faLab()); fold('j:/w/app'); OUT.push(faLab()); fold('j:/w/lib'); OUT.push(faLab(), PAINTS);"
                    " fold('*'); OUT.push(OVT_FOLD.slice(), faLab(), Object.values(carets())); fold('*'); OUT.push(OVT_FOLD.slice(), faLab(), tree().map(r => r[0]));"
                    " fold('*'); OUT.push(OVT_FOLD.slice());"
                    " OVCP.ix = null; OUT.push(faLab()); OVCP.ix = " + js(IXT) + "; SESS = []; OUT.push(faLab(), ovtHtml([]).indexOf('ovtrfa'));")
        a, b, c, paints, k1, lab1, exp1, k2, lab2, rows2, k3, none_ix, none_live, none_html = out
        self.assertEqual((a, b, c, paints), ("Collapse all", "Collapse all", "Expand all", 2))   # flips only when every project is folded
        self.assertEqual((k1, lab1), ([], "Collapse all"))                                # «Expand all» clears every shown key
        self.assertEqual(exp1, [True] * 5)
        self.assertEqual(k2, ["s:s01", "s:s02", "s:s03", "j:/w/app", "j:/w/lib"])         # «Collapse all»: sessions first, projects last (a cap trim keeps projects)
        self.assertEqual((lab2, rows2), ("Expand all", ["P", "P", "E"]))
        self.assertEqual(k3, [])
        self.assertEqual((none_ix, none_live, none_html), (None, None, -1))               # no project rows: no button

    def test_r3_fold_survives_repaint_and_reload_new_session_expanded(self):
        one = h("", "fold('s:s01'); fold('j:/w/lib'); const a = ovtHtml(ovLive(SESS)), b = ovtHtml(ovLive(SESS)); OUT.push(a === b, carets(), LS['sidereus.ovtFold']);")
        same, c0, saved = one
        self.assertTrue(same)                                                              # a poll repaint rebuilds the same folded tree
        self.assertEqual(saved, '["s:s01","j:/w/lib"]')
        ixn = dict(IXT, projects=[dict(p) for p in IXT["projects"]])
        ixn["projects"][1] = dict(ixn["projects"][1], sessions=[{"sid": "s04", "t": 860, "n": 2, "top": "n.py"}])
        two = h("OVCP.ix = " + js(ixn) + ";", "OUT.push(OVT_FOLD.slice(), carets(), tree().filter(r => r[0] === 'P' || r[0] === 'S').map(r => r[1]));",
                boot="LS['sidereus.ovtFold'] = " + js(saved) + ";")
        k, c1, rows = two
        self.assertEqual(k, ["s:s01", "j:/w/lib"])                                         # reload: read once at load
        self.assertEqual((c1["s:s01"], c1["j:/w/lib"]), (False, False))
        self.assertEqual((c1["j:/w/plain"], c1["s:s04"], c1["s:s02"]), (True, True, True))   # a new session (and its project) shows expanded
        self.assertNotIn("s03", rows)
        many = ["k%d" % i for i in range(150)]
        cap = h("", "OUT.push(OVT_FOLD.length, OVT_FOLD[0], OVT_FOLD[99]); fold('s:s02'); OUT.push(OVT_FOLD.length, OVT_FOLD[0], OVT_FOLD[99], JSON.parse(LS['sidereus.ovtFold']).length);",
                boot="LS['sidereus.ovtFold'] = " + js(js(many)) + ";")
        self.assertEqual(cap, [100, "k50", "k149", 100, "k51", "s:s02", 100])             # newest 100 kept; a new key drops the oldest
        bad = h("", "OUT.push(OVT_FOLD.slice());", boot="LS['sidereus.ovtFold'] = " + js(js([1, "s:s01", None, {"a": 1}])) + ";")
        self.assertEqual(bad, [["s:s01"]])                                                 # strings only
        obj = h("", "OUT.push(OVT_FOLD.slice(), carets()['s:s01']);", boot="LS['sidereus.ovtFold'] = '{\"a\": 1}';")
        self.assertEqual(obj, [[], True])

    def test_r3_old_project_fold_survives_session_folds_refold_moves_last(self):
        stale = ["j:/w/app"] + ["s:gone%d" % i for i in range(99)]
        out = h("", "fold('s:s03'); OUT.push(OVT_FOLD.slice());", boot="LS['sidereus.ovtFold'] = " + js(js(stale)) + ";")
        self.assertEqual(out, [["j:/w/app", "s:s03"]])                                     # R3: ended sessions' keys pruned on a known index, the old project fold kept
        unk = h("", "OVCP.ix = null; ovtFoldSet(['s:new1', 's:new2'], true); OUT.push(OVT_FOLD.length, OVT_FOLD[0], OVT_FOLD.slice(-2), OVT_FOLD.indexOf('s:gone0'));",
                boot="LS['sidereus.ovtFold'] = " + js(js(stale)) + ";")
        self.assertEqual(unk, [100, "j:/w/app", ["s:new1", "s:new2"], -1])                 # unknown index: no prune; over 100 the oldest s: keys go first, never j:
        rounds = "".join(
            "SESS = " + js([sess(r * 8 + i) for i in range(1, 9)]) + "; OVCP.ix = " + js({"ok": True, "projects": [{"root": "/w/r%d" % r, "proj": "r%d" % r, "t": 9, "n": 8,
            "sessions": [{"sid": "s%02d" % (r * 8 + i), "t": 100 - i, "n": 1, "top": "x"} for i in range(1, 9)]}]}) + "; fold('*');" for r in range(12))
        many = h("", "ovtFoldSet(['j:/w/old'], true); " + rounds + " OUT.push(OVT_FOLD.slice());")
        self.assertEqual(many[0], ["j:/w/old"] + ["j:/w/r%d" % r for r in range(11)] + ["s:s%02d" % (88 + i) for i in range(1, 9)] + ["j:/w/r11"])   # 12 «Collapse all» rounds: the old fold survives
        mv = h("", "fold('s:s01'); fold('j:/w/lib'); fold('s:s01'); fold('s:s01'); OUT.push(OVT_FOLD.slice()); ovtFoldSet(['j:/w/lib'], true); OUT.push(OVT_FOLD.slice());")
        self.assertEqual(mv, [["j:/w/lib", "s:s01"], ["s:s01", "j:/w/lib"]])               # a re-folded (or re-set) key moves to the end

    def test_r3_folded_not_fetched_cache_kept(self):
        L2 = {"ok": True, "repos": [_repo("/w/app", ["b.py"])]}
        out = h("", "const n = () => GETS.filter(u => u.indexOf('/api/session/changes?sid=') === 0);"
                    " fold('s:s01'); ovtTick(1000); OUT.push(n());"
                    " reply('/api/session/changes?sid=s02', " + js(L2) + "); await tick(); ovtTick(1000); OUT.push(n());"
                    " reply('/api/session/changes?sid=s03', {ok: true, repos: []}); await tick();"
                    " fold('j:/w/app'); GETS = []; ovtTick(1000 + 120000); OUT.push(n(), Object.keys(OVT.d).sort());"
                    " reply('/api/session/changes?sid=s03', {ok: true, repos: []}); await tick();"
                    " GETS = []; fold('j:/w/app'); const t = tree(); OUT.push(t.slice([t.map(r => r.slice(0, 2).join()).indexOf('S,s02') + 1][0])[0].slice(0, 2), n());"
                    " fold('s:s01'); const u = tree(); OUT.push(u.slice(u.map(r => r.slice(0, 2).join()).indexOf('S,s01') + 1, u.map(r => r.slice(0, 2).join()).indexOf('S,s02'))); ovtTick(1000 + 120000); OUT.push(n());"
                    " reply('/api/session/changes?sid=s01', {ok: true, repos: []}); await tick();"
                    " fold('s:s03'); SESS = SESS.filter(x => x.sid !== 's03'); ovtTick(1000 + 120000); OUT.push(Object.keys(OVT.d).sort());")
        first, second, ttl, keys, cached, gets, notes, s01, ended = out
        self.assertEqual(first, ["/api/session/changes?sid=s02"])                         # folded s01 is skipped
        self.assertEqual(second, ["/api/session/changes?sid=s02", "/api/session/changes?sid=s03"])
        self.assertEqual(ttl, ["/api/session/changes?sid=s03"])                           # s02 under a folded project: not refetched past OVT_TTL
        self.assertEqual(keys, ["s02", "s03"])                                             # ...but its copy is kept
        self.assertEqual((cached, gets), (["F", "b.py"], []))                             # unfolded: the last copy at once, no request
        self.assertEqual(notes, [["N", "Loading…"]])                                       # never fetched: unknown, not «no files»
        self.assertEqual(s01, ["/api/session/changes?sid=s01"])
        self.assertEqual(ended, ["s01", "s02"])                                            # a folded session that ended is still dropped

    def test_r4_caret_native_button_children_not_rendered(self):
        d = {"ok": True, "repos": [_repo("/w/app", ["a.py"])]}
        out = h("", "ovtTick(1000); reply('/api/session/changes?sid=s01', " + js(d) + "); await tick(); OUT.push(ovtHtml(ovLive(SESS)));"
                    " fold('s:s01'); OUT.push(ovtHtml(ovLive(SESS))); fold('j:/w/app'); OUT.push(ovtHtml(ovLive(SESS)));")
        raw, f1, f2 = out
        cs = re.findall(r'<div class="?ovtrw[^>]*><button type=button class=ovtrk data-ovtz="([^"]+)" aria-expanded="(?:true|false)" aria-label="Show or hide files" title="[^"]*">'
                        r'<span aria-hidden=true>.</span></button><button type=button class=ovtr([js])', raw)
        self.assertEqual(cs, [("j:/w/app", "j"), ("s:s01", "s"), ("s:s02", "s"), ("j:/w/lib", "j"), ("s:s03", "s")])   # a native button, sibling of the row button
        self.assertNotRegex(raw, r'class="ovtrj ovtre"[^<]*<[^>]*ovtrk|ovtrk[^<]*</button><button type=button class="ovtrj ovtre"')   # ended-only row: no caret
        self.assertIn('data-ovtx="s01"', raw)
        self.assertNotIn('data-ovtx="s01"', f1)                                          # folded: file rows not in the DOM, so never Tab-reachable
        self.assertIn('data-ovts="s01"', f1)
        self.assertNotIn('data-ovts="s01"', f2)
        self.assertIn('data-ovts="s03"', f2)
        ov = _src("web", "js", "49-overview.js")
        self.assertIn(".ovw [data-ovtz]", ov)                                             # 49 routes carets and «Collapse all» to ovtClick
        self.assertRegex(ov, r"if\(t\.hasAttribute\('data-ovtz'\) \|\| t\.hasAttribute\('data-ovtj'\)[^\n]*ovtClick\(t, e\)")
        self.assertNotRegex(CODE, r"T\((?:n\.root|e\.sid|z)\b")                           # a root or sid never goes through T()

    def test_r4_row_label_still_opens_layer(self):
        out = h("", "const go = el => { ovcpClose(false); ovtClick(el); return [OVCP.sid, OVCP.root, OVCP.open, OVCP.ret === el]; };"
                    " fold('s:s01'); fold('j:/w/lib'); OUT.push(OVCP.open, OVT_FOLD.slice());"
                    " OUT.push(go(ovtEl('data-ovts', 's01')), go(ovtEl('data-ovtj', '/w/lib')), OVT_FOLD.slice());")
        open0, k0, sess_, proj, k1 = out
        self.assertEqual((open0, k0), (False, ["s:s01", "j:/w/lib"]))                    # the caret folds only, never opens the layer
        self.assertEqual(sess_, ["s01", "", True, True])                                  # a folded session's row still opens the layer
        self.assertEqual(proj, ["", "/w/lib", True, True])                                # a folded project's row: project selection
        self.assertEqual(k1, k0)                                                           # opening never changes the fold

    def test_css_fills_slot_scrolls_inside_never_sideways(self):
        bare = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
        self.assertRegex(bare, r"\.ovtr\{display:flex;flex-direction:column;min-width:0;min-height:0;")
        self.assertRegex(bare, r"\.ovtrb\{flex:1 1 auto;min-height:0;overflow-x:hidden;overflow-y:auto")
        self.assertRegex(bare, r"\.ovtrfn\{[^}]*text-overflow:ellipsis")
        for k in ("ovtrc", "ovtrv", "ovtrm"):
            self.assertRegex(bare, r"\." + k + r"\{flex:none")                            # counts and «View diff» never shrink or wrap
        self.assertIn("white-space:nowrap", re.search(r"\.ovtrj,\.ovtrs,\.ovtri,\.ovtrmo\{([^}]*)\}", bare).group(1))
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,6}\b", re.sub(r"var\([^)]*\)", "", bare)), [])   # colours only as var() fallbacks
        self.assertNotRegex(SRC, r"ROW_H|offsetHeight|getBoundingClientRect")             # the tree is not measured
        hd = re.search(r"\.ovtrhd\{([^}]*)\}", bare).group(1)                          # heading row: one line, «Collapse all» never wraps
        self.assertIn("display:flex", hd)
        self.assertIn("flex-wrap:nowrap", hd)
        self.assertRegex(bare, r"\.ovtrhd \.ovh\{[^}]*min-width:0;[^}]*white-space:nowrap;text-overflow:ellipsis")
        self.assertRegex(bare, r"\.ovtrfa\{flex:none;[^}]*white-space:nowrap")
        self.assertRegex(bare, r"\.ovtrk,\.ovtrk0\{flex:none;width:18px;height:18px\}")
        self.assertNotRegex(bare, r"\.ovtr>\.ovh")


if __name__ == "__main__":
    unittest.main()
