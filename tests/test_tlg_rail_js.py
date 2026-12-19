"""Timeline light «Changes» rail (77b tlgRail*): tracked files of the repos each Gantt session row wrote in (`wrepos`), untracked left out,
no editor labels, one-line rows (long names ellipsize), fold check / width clamp, file click -> loadDiff at the reply's baseline, hover mark, prefs, unknown state."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import js_all, js_fn
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PRE = r"""
const T = s => s, TV = j => j.msg.replace(/\{(\w+)\}/g, (a, k) => String(j.vars[k]));
const R = {saved: {}, del: [], diff: []};
let STORE = {}, SESS = [], tlCurRows = [];
const tlgC = {}, TLG_MAX_REPOS = 30;
const lsGet = (k, d) => k in STORE ? STORE[k] : d, lsJson = (k, d) => k in STORE ? JSON.parse(STORE[k]) : d, lsSet = (k, v) => { R.saved[k] = v; }, lsDel = k => { R.del.push(k); };
const document = {activeElement: null, getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], addEventListener(){}};
const window = {innerWidth: 1920};
function loadDiff(){ R.diff.push([].slice.call(arguments)); }
function setHtml(){ return false; }
function dragTrack(){}
// R1: shared icon builder stubs (07-file-icons.js)
const fileIco = n => '<i class=ftic></i>', folderIco = (l, o) => '<i class="ftic ftdir' + (o ? ' ftdir-open' : '') + '"></i>';
const txt = h => h.replace(/<[^>]*>/g, '').replace(/\s+/g, ' ');
"""
FIX = r"""
SESS = [{sid: 's1', cwd: '/r/a', project: 'a', ageSec: 5, wrepos: ['/r/a']},
        {sid: 's2', cwd: '/r/b', project: 'b', ageSec: 9, plat: 'pi', wrepos: ['/r/b']},
        {sid: 's3', cwd: '/r/c', project: 'c', ageSec: 20, wrepos: []}];
tlCurRows = [{sess: true, cwd: '/r/a', proj: 'a', items: [{tid: 'sess:/r/a|s1'}]},
             {sess: false, cwd: '/r/a', type: 'Explore', items: [{tid: 'x', aid: 'a1'}]},
             {sess: true, cwd: '/r/b', plat: 'pi', proj: 'b', items: [{tid: 'ext:pi|s2', sid: 's2'}]},
             {sess: true, cwd: '/r/c', proj: 'c', items: [{tid: 'sess:/r/c|s3'}]}];
tlgC['/r/a'] = {d: {ok: true, base: 'abc1234', files: [
  {path: 'src/x.js', add: 3, del: 1, patch: 'SECRETPATCH', msg: 'SECRETMSG',
   own: [{sid: 's1', main: true}, {sid: 's1', main: false, lab: '[pl:p/impl] Fix rail', agent: 'impl'}]},
  {path: 'new.txt', new: true, add: 9, del: 0, own: [{sid: 's1', main: true}]},
  {path: 'z.md', add: 2, del: 2}]}};
tlgC['/r/b'] = {d: {ok: true, base: '', files: [
  {path: 'lib/<b>y.py', add: 1, del: 0, conflict: true, own: [{sid: 's2', main: false, lab: '', agent: 'worker'}]}]}};
"""


def run(body, store=None, fix=True):
    src = js_all()
    lets = "\n".join(m.group(0) for m in re.finditer(r"^let tlgRail\w+ = .*$", src, re.M))
    consts = re.search(r"^const TLG_RAIL_TRACK_MIN = .*$", src, re.M).group(0)
    fns = ("esc", "tlgAge", "tlgName", "tlgSessions", "tlgSid", "tlgReposAll", "tlgRepos", "tlgNum", "tlgNoGit", "tlgRepoName",
           "tlgRailFits", "tlgRailWClamp", "tlgRailItemSid", "tlgRailSess", "tlgRailSessOf", "tlgRailWrote", "tlgRailLinks", "tlgRailRepos", "tlgRailD",
           "tlgRailGroups", "tlgRailEmptySt", "tlgRailCount", "tlgRailFile", "tlgRailSt", "tlgRailGroupHtml", "tlgRailBody",
           "tlgRailTree", "tlgRailBr", "tlgRailBrHtml", "tlgRailRepoHead", "tlgRailKeys", "tlgRailAllFolded", "tlgRailFoldSet", "tlgRailTabInner", "tlgRailCls", "tlgRailPanelHtml", "tlgRailHtml", "tlgRailNmW", "tlgRailFeedW", "tlgRailFitNow", "tlgRailApply",
           "tlgRailTab", "tlgRailClose", "tlgRailOpen", "tlgRailHi")
    esc = re.search(r"^const esc = .*?;$", src, re.M | re.S).group(0)
    js = (PRE + "STORE = " + json.dumps(store or {}) + ";\n" + esc + "\n" + consts + "\n" + lets + "\n"
          + "\n".join(js_fn(n) for n in fns[1:]) + "\n" + (FIX if fix else "") + body
          + "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlgRail(unittest.TestCase):
    def test_r1_groups_by_written_repos(self):
        r = run("R.g = tlgRailGroups().map(g => ({k: g.key, f: g.files.map(x => x.f.path)}));"
                "R.n = tlgRailCount(); R.h = tlgRailBody(); R.rp = tlgRailRepos();")
        self.assertEqual(r["g"], [
            {"k": "S|/r/a", "f": ["src/x.js", "z.md"]},                              # unowned tracked z.md is listed too
            {"k": "S|pi|/r/b", "f": ["lib/<b>y.py"]}])                               # pi row joins by sid; /r/c wrote nowhere
        self.assertEqual(r["n"], 3)                                                  # listed rows only: new.txt left out
        self.assertEqual(r["rp"], [{"ck": "/r/a", "cwd": "/r/a", "sid": "s1"}, {"ck": "/r/b", "cwd": "/r/b", "sid": ""}])
        h = r["h"]
        for lab in ("tlgred", "Main session", "Fix rail", "worker", "impl"):   # rows carry no editor labels
            self.assertNotIn(lab, h)
        self.assertRegex(h, r'data-p="z\.md"[^>]*><i class=ftic></i><span class=tlgrfn>z\.md</span><span class=tlga>\+2</span><span class=tlgd>−2</span></button>')
        self.assertNotIn("other files", h)
        self.assertNotIn('data-k="S|/r/c"', h)                         # a session that wrote nowhere has no group
        self.assertNotIn("new.txt", h)
        self.assertIn("lib/&lt;b&gt;y.py", h)
        self.assertNotIn("<b>y", h)
        for leak in ("SECRETPATCH", "SECRETMSG", "[pl:"):
            self.assertNotIn(leak, h)
        self.assertIn("Also edited by another live session within 30 min:", h)

    def test_r2_fold_and_clamp(self):
        r = run("R.f = [[1708, 340], [1368, 340], [1092, 264], [892, 260]].map(a => tlgRailFits(a[0], a[1], 280));"
                "R.w = [tlgRailWClamp(480, 1368, 340), tlgRailWClamp(100, 1708, 340), tlgRailWClamp(900, 1708, 340)];"
                "tlgRailFit = false; R.h = txt(tlgRailHtml()); R.cls = tlgRailCls(); tlgRailFit = true; R.cls2 = tlgRailCls();")
        self.assertEqual(r["f"], [True, True, False, False])
        self.assertEqual(r["w"], [306, 240, 480])
        self.assertEqual(1368 - 340 - 12 - r["w"][0] - 10, 700)
        self.assertIn("Changes 3", r["h"])
        self.assertEqual((r["cls"], r["cls2"]), ("tlgr tlgrf", "tlgr tlgrd"))

    def test_r3_click_opens_diff_and_hover_marks_one_group(self):
        r = run("tlgRailOpen('/r/a', 'src/x.js'); tlgC['/r/a'].d.base = ''; tlgRailOpen('/r/a', ''); tlgRailOpen('/etc', 'passwd');"
                "const mk = k => ({dataset: {k}, on: false, classList: {toggle(c, v){ this.o.on = v; }}});"
                "const els = ['S|/r/a', 'S|pi|/r/b'].map(mk); els.forEach(e => e.classList.o = e);"
                "R.n = tlgRailHi('S|pi|/r/b', {querySelectorAll: () => els}); R.on = els.map(e => e.on);"
                "tlgRailHi('', {querySelectorAll: () => els}); R.off = els.map(e => e.on);")
        self.assertEqual(r["diff"], [["/r/a", "src/x.js", "b:abc1234", "", "s1"], ["/r/a", "", "work", "", "s1"]])
        self.assertEqual((r["n"], r["on"], r["off"]), (1, [False, True], [False, False]))
        self.assertIn('data-tlgrf data-ck="/r/a" data-p="src/x.js"', run("R.h = tlgRailBody();")["h"])

    def test_r4_prefs(self):
        r = run("R.on = tlgRailOn; R.w = tlgRailW;", {"chouette.tlgit": "1", "chouette.tlgw": "420", "chouette.tlgUntr": "1"})
        self.assertEqual((r["on"], r["w"]), (True, 280))
        r = run("R.on = tlgRailOn; R.w = tlgRailW;", {"chouette.tlgRail": "0", "chouette.tlgRailW": "350"})
        self.assertEqual((r["on"], r["w"]), (False, 350))
        self.assertEqual(run("R.w = tlgRailW;", {"chouette.tlgRailW": "9999"})["w"], 280)
        r = run("tlgRailClose(); R.a = Object.assign({}, R.saved); tlgRailTab(); R.b = Object.assign({}, R.saved);"
                "tlgRailFit = false; R.saved = {}; tlgRailTab(); R.ov = tlgRailOv; R.c = R.saved; tlgRailTab(); R.ov2 = tlgRailOv;")
        self.assertEqual((r["a"], r["b"]), ({"chouette.tlgRail": "0"}, {"chouette.tlgRail": "1"}))
        self.assertEqual((r["ov"], r["c"], r["ov2"]), (True, {}, False))   # overlay state is never saved

    def test_two_repos_same_path_named_by_repo(self):
        r = run("SESS[0].repos = SESS[0].wrepos = ['/r/a', '/r/w']; const own = [{sid: 's1', main: true}];"
                "tlgC['/r/a'].d.files.push({path: 'src/t.ts', add: 1, del: 0, own}); tlgC['/r/a'].d.branch = 'main';"
                "tlgC['/r/w'] = {d: {ok: true, base: '', branch: 'fix/<w>', files: [{path: 'src/t.ts', add: 2, del: 0, own}]}};"
                "R.h = tlgRailBody(); R.sub = (R.h.match(/<div class=tlgrsub[^>]*>.*?<\\/div>/g) || []).map(txt);"
                "R.hd = txt((R.h.match(/<button[^>]*data-tlgrgf[^>]*>.*?<\\/button>/) || [''])[0]);")
        self.assertEqual(r["sub"], ["amain", "wfix/&lt;w&gt;"])              # each repo sub-header carries its own branch
        self.assertNotIn("main", r["hd"])                              # multi-repo: no branch on the group header
        self.assertIn("fix/&lt;w&gt;", r["h"])
        self.assertIn('title="w · src/t.ts"', r["h"])

    def test_single_repo_branch_on_header(self):
        r = run("tlgC['/r/a'].d.branch = 'feat/x'; R.h = tlgRailBody();"
                "R.hd = txt((R.h.match(/<button[^>]*data-tlgrgf[^>]*data-k=\"S\\|\\/r\\/a\"[^>]*>.*?<\\/button>/) || [''])[0]);"
                "tlgC['/r/a'].d.branch = ''; R.h2 = tlgRailBody();")
        self.assertIn("feat/x", r["hd"])
        self.assertNotIn("tlgrbr", r["h2"])                            # detached / unborn: nothing shown

    def test_files_as_folder_tree(self):
        r = run("const own = [{sid: 's1', main: true}]; tlgC['/r/b'].d.files = []; tlgC['/r/a'].d.files = ["
                "{path: 'src/cart/total.ts', add: 1, del: 0, own}, {path: 'src/cart/fmt.ts', add: 1, del: 0, own},"
                "{path: 'src/ui/a/b/Btn.tsx', add: 1, del: 0, own}, {path: 'README.md', add: 1, del: 0, own}];"
                "R.rows = (tlgRailBody().match(/class=(tlgrdir|tlgri)[^>]*style=\"--d:\\d+\"[^>]*>(<i class=[^>]*><\\/i>)?(<span class=tlgrfn>)?[^<]*/g) || [])"
                ".map(x => x.match(/--d:(\\d+)/)[1] + ' ' + x.replace(/^.*>/, ''));")
        self.assertEqual(r["rows"], ["0 src/", "1 cart/", "2 total.ts", "2 fmt.ts", "1 ui/a/b/", "2 Btn.tsx", "0 README.md"])

    def test_linked_repos_with_changes_in_one_keep_branch_on_header(self):
        r = run("SESS[0].repos = SESS[0].wrepos = ['/r/a', '/r/w']; tlgC['/r/a'].d.branch = 'dev'; tlgC['/r/w'] = {d: {ok: true, branch: 'wt', files: []}};"
                "R.h = tlgRailBody(); R.hd = txt((R.h.match(/<button[^>]*data-k=\"S\\|\\/r\\/a\"[^>]*>.*?<\\/button>/) || [''])[0]);"
                "tlgC['/r/a'].d.files = []; R.h2 = tlgRailBody();"
                "R.hd2 = txt((R.h2.match(/<button[^>]*data-k=\"S\\|\\/r\\/a\"[^>]*>.*?<\\/button>/) || [''])[0]);")
        self.assertNotIn("tlgrsub", r["h"])                            # two links, files from one repo: no sub-header
        self.assertIn("dev", r["hd"])
        self.assertNotIn('data-k="S|/r/a"', r["h2"])                   # no edited file: the group is gone

    def test_fold_group_and_all(self):
        r = run("tlgRailFoldSet(['S|/r/a'], true); R.s1 = R.saved['chouette.tlgRailFold']; R.h = tlgRailBody();"
                "tlgRailFoldSet(tlgRailSess().map(s => s.key), true); R.all = tlgRailAllFolded();"
                "tlgRailFoldSet(tlgRailSess().map(s => s.key), false); R.none = tlgRailFold.length;",
                {"chouette.tlgRailFold": "[\"S|/r/c\", 3]"})
        self.assertEqual(r["s1"], '["S|/r/c","S|/r/a"]')                # stored pref kept, non-strings dropped
        self.assertIn('data-k="S|/r/a" aria-expanded="false"', r["h"])
        self.assertNotIn("src/x.js", r["h"])                            # folded group hides its rows
        self.assertIn("lib/&lt;b&gt;y.py", r["h"])                      # other groups stay open
        self.assertEqual((r["all"], r["none"]), (True, 0))

    def test_more_button_per_repo(self):
        r = run("SESS[0].repos = SESS[0].wrepos = ['/r/a', '/r/w']; const own = [{sid: 's1', main: true}];"
                "for(let i = 0; i < 12; i++) tlgC['/r/a'].d.files.push({path: 'f' + i, add: 1, del: 0, own});"
                "tlgC['/r/w'] = {d: {ok: true, files: [{path: 'g1', add: 1, del: 0, own}, {path: 'g2', add: 1, del: 0, own}]}};"
                "R.m = (tlgRailBody().match(/<button[^>]*data-tlgrm[^>]*>[^<]*/g) || []).map(s => [s.match(/data-ck=\"([^\"]*)\"/)[1], s.replace(/^.*>/, '')]);")
        self.assertEqual(r["m"], [["/r/a", "+2 more in a"], ["/r/w", "+2 more in w"]])   # 14 tracked in a (z.md unowned)

    def test_unknown_is_not_zero(self):
        r = run("delete tlgC['/r/a']; delete tlgC['/r/b']; R.n = tlgRailCount(); R.h = txt(tlgRailHtml()); R.b = tlgRailBody();")
        self.assertIsNone(r["n"])
        self.assertNotRegex(r["h"], r"Changes \d")
        self.assertIn("Not fetched yet", r["b"])
        self.assertNotIn("No changes", r["b"])
        r = run("tlgC['/r/a'].d.files = []; delete tlgC['/r/b']; R.a = tlgRailEmptySt();"
                "tlgC['/r/b'] = {d: {ok: true, files: [{path: 'q', new: true, add: 1, del: 0}]}}; R.b = tlgRailEmptySt(); R.h = tlgRailBody(); R.n = tlgRailCount();"
                "tlgC['/r/a'] = tlgC['/r/b'] = {d: {ok: false, msg: 'Not a git repository.'}}; R.c = tlgRailEmptySt();")
        self.assertEqual((r["a"], r["b"], r["c"]), ("wait", "none", "nogit"))
        self.assertIn("No changes", r["h"])                            # untracked only: no changes, count 0
        self.assertEqual(r["n"], 0)

    def test_read_only_repo_gives_no_group(self):
        r = run("SESS[0].repos = ['/r/a', '/r/w']; SESS[0].wrepos = ['/r/w'];"
                "tlgC['/r/w'] = {d: {ok: true, files: [{path: 'w.txt', add: 1, del: 0}]}};"
                "R.g = tlgRailGroups().map(g => [g.key, g.files.map(x => x.e.ck + ':' + x.f.path)]); R.rp = tlgRailRepos().map(e => e.ck);"
                "SESS[0].wrepos = []; R.g2 = tlgRailGroups().map(g => g.key); R.rp2 = tlgRailRepos().map(e => e.ck);")
        self.assertEqual(r["g"], [["S|/r/a", ["/r/w:w.txt"]], ["S|pi|/r/b", ["/r/b:lib/<b>y.py"]]])   # /r/a only read
        self.assertEqual(r["rp"], ["/r/w", "/r/b"])                    # a read-only repo is never fetched for the rail
        self.assertEqual((r["g2"], r["rp2"]), (["S|pi|/r/b"], ["/r/b"]))

    def test_written_repos_union_over_rows(self):
        # Same cwd after /clear: the newer row wrote nothing, the older one wrote /r/a -> the group still shows it.
        r = run("SESS.unshift({sid: 's0', cwd: '/r/a', project: 'a', ageSec: 1, wrepos: []});"
                "tlCurRows[0].items.push({tid: 'sess:/r/a|s0'}); R.g = tlgRailGroups().map(g => g.key);"
                "SESS[1].wrepos = []; R.g2 = tlgRailGroups().map(g => g.key);")
        self.assertEqual(r["g"], ["S|/r/a", "S|pi|/r/b"])
        self.assertEqual(r["g2"], ["S|pi|/r/b"])

    def test_ended_row_in_same_cwd_is_not_linked_by_cwd(self):
        # Overview passes live rows only; an ended pi row in the same folder (pre-/clear) must not lend its repos.
        r = run("SESS.push({sid: 's2old', cwd: '/r/b', project: 'b', ageSec: 900, plat: 'pi', wrepos: ['/r/w']});"
                "R.w = Array.from(tlgRailWrote(tlgRailSessOf([SESS[1]])[0]).keys());")
        self.assertEqual(r["w"], ["/r/b"])

    def test_absent_wrepos_falls_back_to_own_root(self):
        r = run("delete SESS[0].wrepos; SESS[0].repos = ['/r/w']; tlgC['/r/w'] = {d: {ok: true, files: [{path: 'w', add: 1, del: 0}]}};"
                "R.rp = tlgRailRepos().map(e => e.ck); R.g = tlgRailGroups()[0].files.map(x => x.e.ck + ':' + x.f.path);")
        self.assertEqual(r["rp"], ["/r/a", "/r/b"])                    # own root only, never `repos`
        self.assertEqual(r["g"], ["/r/a:src/x.js"])                    # fallback link: owned files only, z.md left out

    def test_row_without_wrepos_lists_only_owned_files(self):
        # Codex-like row (no `wrepos`) in /r/a, which a cc session (s1, wrepos) dirtied.
        add = ("SESS.push({sid: 'cx1', cwd: '/r/a', project: 'a', ageSec: 3, plat: 'cx'});"
               "tlCurRows.push({sess: true, cwd: '/r/a', plat: 'cx', proj: 'a', items: [{tid: 'ext:cx|cx1', sid: 'cx1'}]});")
        r = run(add + "R.g = tlgRailGroups().map(g => [g.key, g.files.map(x => x.f.path)]);"
                "tlgC['/r/a'].d.files.push({path: 'cx.txt', add: 1, del: 0, own: [{sid: 'cx1', main: true}]});"
                "R.g2 = tlgRailGroups().map(g => [g.key, g.files.map(x => x.f.path)]);")
        self.assertEqual(r["g"], [["S|/r/a", ["src/x.js", "z.md"]], ["S|pi|/r/b", ["lib/<b>y.py"]]])   # no cx group
        self.assertEqual(r["g2"], [["S|/r/a", ["src/x.js", "z.md", "cx.txt"]], ["S|pi|/r/b", ["lib/<b>y.py"]],
                                   ["S|cx|/r/a", ["cx.txt"]]])         # cc row with wrepos still lists unowned z.md

    def test_wrepos_wins_over_fallback_in_one_group(self):
        r = run("SESS.unshift({sid: 's0', cwd: '/r/a', project: 'a', ageSec: 1}); tlCurRows[0].items.push({tid: 'sess:/r/a|s0'});"
                "R.g = tlgRailGroups()[0].files.map(x => x.f.path);")
        self.assertEqual(r["g"], ["src/x.js", "z.md"])

    def test_count_dedupes_a_repo_two_groups_wrote(self):
        r = run("SESS[1].wrepos = ['/r/b', '/r/a']; R.rows = tlgRailGroups().reduce((a, g) => a + g.files.length, 0); R.n = tlgRailCount();"
                "R.h = tlgRailBody();")
        self.assertEqual((r["rows"], r["n"]), (5, 3))
        self.assertEqual(r["h"].count('data-p="z.md"'), 2)            # listed in both groups, counted once

    def test_long_name_row_is_one_line_that_ellipsizes(self):
        nm = "adr0008-service-and-call-audit-" + "x" * 80 + ".md"
        r = run("tlgC['/r/a'].d.files = [{path: 'docs/" + nm + "', add: 12, del: 3, own: [{sid: 's1', main: true}]}]; R.h = tlgRailBody();")
        self.assertRegex(r["h"], r'<span class=tlgrfn>' + re.escape(nm) + r'</span><span class=tlga>\+12</span><span class=tlgd>−3</span>')
        with open(os.path.join(ROOT, "web", "css", "22b-timeline-rail.css"), encoding="utf-8") as fh:
            css = fh.read()
        rules = {}
        for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
            for s in sel.split(","):
                rules.setdefault(s.strip(), []).append(body)
        decl = lambda s: ";".join(rules.get(s, []))   # noqa: E731
        for k in ("min-width:0", "overflow:hidden", "text-overflow:ellipsis", "white-space:nowrap"):
            self.assertIn(k, decl(".tlgrfn"))
        self.assertIn("flex-wrap:nowrap", decl(".tlgri"))                 # +N -M never drops to a second line
        self.assertIn("flex:0 0 auto", decl(".tlgri > .tlga"))
        self.assertIn("overflow-x:hidden", decl("#tlgrb"))                # the list never scrolls sideways
        self.assertIn("flex:0 1 auto", decl(".tlgrgh .tlp"))              # header name shrinks before branch and count
        self.assertIn("flex:none", decl(".tlgrgn"))
        self.assertNotIn(".tlgred", css)

    def test_empty_when_no_session_wrote(self):
        r = run("SESS.forEach(x => { x.wrepos = []; }); R.st = tlgRailEmptySt(); R.n = tlgRailCount(); R.b = txt(tlgRailBody());")
        self.assertEqual((r["st"], r["n"]), ("", None))
        self.assertIn("No session on the timeline changed a repository", r["b"])


if __name__ == "__main__":
    unittest.main()
