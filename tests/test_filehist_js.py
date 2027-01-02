"""File history UI (40e-filehist.js + the 40d «Files» palette group): R1 match/cap/escape, R2 row fields with no body
keys, R3 edit/commit interleave, R4 click -> tlJumpTo(sid, t). Node with stubs; no live files, clock or network."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e

FNS = ("cpMatchBy", "cpBase", "cpTabsOff", "cpPipeOn", "cpTplEn", "cpPipeRows", "cpToolRows", "cpProjRows", "cpItemRow",
       "cpGroupsHtml", "cpGoItem", "fhRows", "fhMerge", "fhWho", "fhEditRow", "fhCommitRow", "fhStill", "fhMaybe", "fhNotes", "fhBodyHtml", "fhOpen", "fhCovers",
       "fhClose", "fhClick", "fhJump")

STUB = r"""
const LOG = [];
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = s => s;
const lsGet = (k, d) => d;
var FEATS = {};
const PLS = {off: true, projs: null, data: {}};
const TOOLS = {ok: true, items: []};
const TOOL_SCOPE = {}, CP_KIND = {};
const CP_CAP = 8;
const strProjList = () => [];
const agoAt = t => 'ago:' + t;
const hhmm = t => 'hm:' + t;
const cpSessRow = () => '';
const cpRowKey = x => x.cpk + ':' + x.key;
let FHL = null, FHP = null, fhSeq = 0, FHP_RET = null;
let PAINTS = 0;
function fhPaint(){ PAINTS++; }
const window = {innerWidth: 1920};
const document = {getElementById: () => null, activeElement: null, body: {}};
const GJ = [];
const getJSON = url => new Promise((res, rej) => GJ.push({url, res, rej}));
"""


def run(body, extra=""):
    src = STUB + extra + "\n" + "\n".join(js_fn(n) for n in FNS) + "\nconst R = {};\n(async () => {\n" + body \
        + "\n})().then(() => process.stdout.write(JSON.stringify(R)));"
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


FILES = ("FHL = {ok: true, partial: false, files: ["
         "{p: '/w/app/chouette/file_owner.py', rel: 'chouette/file_owner.py', repo: '/w/app', proj: 'app', t: 300, n: 4},"
         "{p: '/w/app/tests/test_file_owner.py', rel: 'tests/test_file_owner.py', repo: '/w/app', proj: 'app', t: 200, n: 1},"
         "{p: '/w/lib/<b>.md', rel: '<b>.md', repo: '/w/lib', proj: 'lib', t: 100, n: 2}]};")
EDITS = ("[{t: 50, sid: 'aaaaaaaa-1', sid8: 'aaaaaaaa', proj: 'app', aid: 'main', agent: '', desc: '', model: 'claude-x'},"
         "{t: 30, sid: 'bbbbbbbb-2', sid8: 'bbbbbbbb', proj: 'app', aid: 'a1', agent: 'chouette-implementer',"
         " desc: '<i>fix</i> slice', model: ''}]")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FileHistJs(unittest.TestCase):
    def test_r1_match_order_and_hay(self):
        R = run(FILES + "R.owner = fhRows('file_owner').rows.map(x => x.rel); R.proj = fhRows('lib').rows.map(x => x.rel);"
                "R.two = fhRows('app test').rows.map(x => x.rel); R.none = fhRows('zzz').rows.length;")
        self.assertEqual(R["owner"], ["chouette/file_owner.py", "tests/test_file_owner.py"])   # server order kept (newest first)
        self.assertEqual(R["proj"], ["<b>.md"])   # hay includes the project
        self.assertEqual(R["two"], ["tests/test_file_owner.py"])
        self.assertEqual(R["none"], 0)

    def test_r1_unknown_is_not_empty(self):
        R = run("R.wait = fhRows('x').wait; FHL = {ok: false}; R.err = fhRows('x').err;"
                "FHL = {ok: true, partial: true, files: []}; R.html = cpGroupsHtml('zzz', [], '').html;")
        self.assertTrue(R["wait"])
        self.assertTrue(R["err"])
        self.assertIn("Files", R["html"])   # a partial scan with no match still says the list may be incomplete
        self.assertIn("still being read", R["html"])
        self.assertNotIn("No matches.", R["html"])

    def test_r1_group_last_capped_and_escaped(self):
        R = run("FHL = {ok: true, files: Array.from({length: 11}, (_, i) => ({p: '/w/a/f' + i + '.py', rel: 'f' + i + '.py',"
                " proj: 'a', t: 100 - i, n: i + 1})).concat([{p: '/w/a/<x>.py', rel: '<x>.py', proj: 'a', t: 1, n: 1}])};"
                "const g = cpGroupsHtml('py', [], ''); R.kinds = g.rows.map(x => x.cpk);"
                "R.more = (g.html.match(/<div class=cmdkmore>[^<]*/) || [''])[0].slice(20);"
                "R.esc = cpGroupsHtml('<x>', [], '').html;")
        self.assertEqual(R["kinds"], ["file"] * 8)
        self.assertEqual(R["more"], "+4 more")
        self.assertIn("&lt;x&gt;.py", R["esc"])
        self.assertNotIn("<x>", R["esc"])
        self.assertIn('title="/w/a/&lt;x&gt;.py"', R["esc"])   # abs path in the title
        self.assertIn("1 edit<", R["esc"])
        self.assertIn("ago:1", R["esc"])

    def test_r2_edit_rows_fields_only(self):
        R = run("const e = " + EDITS + ";"
                "R.main = fhEditRow(e[0], 0); R.sub = fhEditRow(e[1], 1);"
                "R.keys = Object.keys(fhMerge(e, []).find(x => x.k === 'e').e).sort();")
        self.assertIn(">main<", R["main"])
        self.assertIn("app · aaaaaaaa · claude-x", R["main"])
        self.assertIn("&lt;i&gt;fix&lt;/i&gt; slice", R["sub"])   # description escaped, never markup
        self.assertNotIn("<i>", R["sub"])
        self.assertIn("app · bbbbbbbb · —", R["sub"])   # unknown model (pi) = «—»
        self.assertIn('data-fhi="1"', R["sub"])
        self.assertIn("hm:30", R["sub"])
        for body in ("old_string", "new_string", "content", "input"):
            self.assertNotIn(body, R["keys"])
            self.assertNotIn(body, R["main"] + R["sub"])

    def test_r3_merge_and_commits_unknown(self):
        R = run("const e = " + EDITS + ";"
                "R.m = fhMerge(e, [{h: 'abc1234', t: 40, s: 'Fix: <a>'}, {h: 'def5678', t: 50, s: 'tie'}]).map(x => x.k + x.t);"
                "R.c = fhCommitRow({h: 'abc1234', t: 40, s: 'Fix: <a>'});"
                "FHP = {p: '/w/app/x', st: 'ok', d: {ok: true, repo: '/w/app', edits: e, commits: null}, rows: [], note: ''};"
                "R.nul = fhNotes();"
                "FHP.d.commits = []; R.empty = fhNotes(); FHP.d.repo = ''; R.norepo = fhNotes();"
                "FHP.d.repo = '/w/app'; FHP.d.cut = true; FHP.d.partial = true; R.cut = fhNotes();")
        self.assertEqual(R["m"], ["c50", "e50", "c40", "e30"])   # newest first; a commit sorts above an edit of the same second
        self.assertIn("⎇ abc1234", R["c"])
        self.assertIn("Fix: &lt;a&gt;", R["c"])
        self.assertIn("Commits not loaded", R["nul"])   # null = unknown, never «no commits»
        self.assertEqual(R["empty"], "")
        self.assertIn("Not in a git repository", R["norepo"])
        self.assertIn("Showing the newest 2 edits", R["cut"])
        self.assertIn("still being read", R["cut"])

    def test_r2_late_reply_for_old_path_dropped(self):
        R = run("const a = fhOpen('/w/a'); const b = fhOpen('/w/b');"
                "R.urls = GJ.map(x => x.url);"
                "GJ[1].res({ok: true, rel: 'b', repo: '/w', edits: [{t: 9, sid: 's'}], commits: []}); await b;"
                "GJ[0].res({ok: true, rel: 'a', repo: '/w', edits: [], commits: []}); await a;"
                "R.p = FHP.p; R.st = FHP.st; R.n = FHP.rows.length;"
                "fhClose(); R.closed = FHP;")
        self.assertEqual(R["urls"], ["/api/filehist/file?path=%2Fw%2Fa", "/api/filehist/file?path=%2Fw%2Fb"])
        self.assertEqual([R["p"], R["st"], R["n"]], ["/w/b", "ok", 1])
        self.assertIsNone(R["closed"])

    def test_aged_out_404_reads_no_edits_not_could_not_load(self):
        # The 60 s cached list can still show a file that just left the 7-day store: its 404 is «no edits», not a failure.
        R = run("const a = fhOpen('/w/a'); const e = new Error('HTTP 404'); e.status = 404; GJ[0].rej(e); await a;"
                "R.st = FHP.st; R.body = fhBodyHtml(); R.notes = fhNotes();"
                "const b = fhOpen('/w/b'); const f = new Error('HTTP 500'); f.status = 500; GJ[1].rej(f); await b;"
                "R.err = fhBodyHtml();")
        self.assertEqual(R["st"], "gone")
        self.assertIn("No edits in the last 7 days", R["body"])
        self.assertEqual(R["notes"], "")
        self.assertIn("Could not load", R["err"])

    def test_maybe_bash_sentence(self):
        show = "FHP = {p: '/w/a', st: 'ok', d, rows: fhMerge(d.edits, d.commits), note: ''}; return [fhBodyHtml(), fhNotes()];"
        R = run("const f = (edits, commits, x) => { const d = Object.assign({ok: true, repo: '/w', edits, commits}, x); " + show + " };"
                "R.bare = f([], [], {maybe: 7}); R.com = f([], [{h: 'abc1234', t: 9, s: 'x'}], {maybe: 7});"
                "R.ed = f(" + EDITS + ", [], {maybe: 7}); R.none = f([], [], {}); R.fill = f([], [], {maybe: 7, partial: true});")
        said = "May have been changed through Bash, last hm:7 — the session is not known"
        self.assertIn(said, R["bare"][0])
        self.assertEqual(R["bare"][1], "")                  # said once
        for k in ("com", "ed"):
            self.assertNotIn(said, R[k][0])
            self.assertIn(said, R[k][1])
        for k in ("bare", "com", "ed", "fill"):
            self.assertNotIn("No edits", "".join(R[k]))
        self.assertIn(said, R["fill"][0])
        self.assertIn("still being read", R["fill"][1])
        self.assertIn("No edits in the last 7 days", R["none"][0])   # negative control
        self.assertNotIn("Bash", "".join(R["none"]))

    def test_still_reading_is_not_no_edits(self):
        R = run("const a = fhOpen('/w/a'); const e = new Error('HTTP 503'); e.status = 503; GJ[0].rej(e); await a;"
                "R.st = FHP.st; R.busy = fhBodyHtml();"
                "const b = fhOpen('/w/b'); GJ[1].res({ok: true, partial: true, repo: '/w', edits: [], commits: []}); await b;"
                "R.part = fhBodyHtml(); R.note = fhNotes();")
        self.assertEqual(R["st"], "wait")
        for k in ("busy", "part"):
            self.assertIn("Edit history is still being read", R[k])
            self.assertNotIn("No edits", R[k])
        self.assertEqual(R["note"], "")

    def test_bash_row_and_palette_label(self):
        R = run("const e = " + EDITS + "; e[0].bash = true; R.bash = fhEditRow(e[0], 0); R.edit = fhEditRow(e[1], 1);"
                "FHL = {ok: true, files: [{p: '/w/a/<x>.py', rel: '<x>.py', proj: 'a', t: 5, n: 0, maybe: 5}, {p: '/w/a/x2.py', rel: 'x2.py', proj: 'a', t: 4, n: 2}]};"
                "R.pal = cpGroupsHtml('x', [], '').html;")
        self.assertIn("app · aaaaaaaa · claude-x · Bash<", R["bash"])
        self.assertIn('data-fhi="0"', R["bash"])            # the same Timeline jump
        self.assertNotIn("Bash", R["edit"])
        self.assertIn("a · maybe through Bash<", R["pal"])
        self.assertNotIn("0 edit", R["pal"])
        self.assertIn("2 edits<", R["pal"])
        self.assertIn("&lt;x&gt;.py", R["pal"])
        self.assertNotIn("<x>", R["pal"])

    def test_wide_jump_closes_panel_when_it_covers_the_cursor(self):
        # 1920: a recent edit pins the cursor near the right edge, under the right-docked panel -> close; elsewhere keep it.
        extra = "const tlJumpTo = async () => 'ok';"
        body = ("const e = " + EDITS + "; let CUR = null;"
                "const R0 = {left: 1264, right: 1904, top: 16, bottom: 736, width: 640, height: 720};"
                "document.getElementById = id => id === 'fhp' ? {getBoundingClientRect: () => R0}"
                " : id === 'tlcur' && CUR ? {getBoundingClientRect: () => CUR} : null;"
                "const open = () => { FHP = {p: '/w/x', st: 'ok', d: {ok: true, repo: '/w', edits: e, commits: []}, rows: fhMerge(e, []), note: ''}; };"
                "open(); CUR = {left: 1700, right: 1701, top: 0, bottom: 900, width: 1, height: 900}; await fhJump(1); R.under = FHP;"
                "open(); CUR = {left: 600, right: 601, top: 0, bottom: 900, width: 1, height: 900}; await fhJump(1); R.beside = !!FHP;")
        R = run(body, extra)
        self.assertIsNone(R["under"])
        self.assertTrue(R["beside"])

    def test_r4_click_calls_tljumpto(self):
        extra = "let JR = 'ok'; const tlJumpTo = async (sid, t) => { LOG.push([sid, t]); return JR; };"
        R = run("const e = " + EDITS + ";"
                "FHP = {p: '/w/x', st: 'ok', d: {ok: true, repo: '/w', edits: e, commits: []}, rows: fhMerge(e, []), note: ''};"
                "const btn = {getAttribute: () => '1'};"
                "fhClick({target: {closest: s => s === '[data-fhi]' ? btn : null}}); await new Promise(r => setTimeout(r, 1));"
                "R.log = LOG.slice(); R.ok = FHP.note;"
                "JR = 'nosess'; await fhJump(0); R.nosess = FHP.note;"
                "JR = 'out'; await fhJump(0); R.out = FHP.note;"
                "window.innerWidth = 900; JR = 'ok'; await fhJump(0); R.narrow = FHP; R.all = LOG.slice();", extra)
        self.assertEqual(R["log"], [["bbbbbbbb-2", 30]])   # row 1 of the merged list = the subagent edit at t=30
        self.assertEqual(R["all"][1], ["aaaaaaaa-1", 50])
        self.assertEqual(R["ok"], "")
        self.assertIn("not shown on the Timeline", R["nosess"])
        self.assertIn("outside the Timeline window", R["out"])
        self.assertIsNone(R["narrow"])   # narrow window: the panel steps aside so the flashed row is visible

    def test_r4_missing_tljumpto_and_dispatch(self):
        R = run("FHP = {p: '/w/x', st: 'ok', d: {ok: true}, rows: fhMerge([{t: 1, sid: 's', aid: 'main'}], []), note: ''};"
                "await fhJump(0); R.note = FHP.note; FHP = null;"
                "cpGoItem({cpk: 'file', p: '/w/app/a.py'}); R.url = GJ.length ? GJ[0].url : '';")
        self.assertEqual(R["note"], "Could not open the Timeline")
        self.assertEqual(R["url"], "/api/filehist/file?path=%2Fw%2Fapp%2Fa.py")

    def test_close_with_a_replaced_opener_focuses_the_open_tab(self):
        r = run("const H = []; kbHold = s => H.push(s); let n = 0; const op = c => ({isConnected: c, focus(){ n++; }});"
                "FHP_RET = op(false); fhClose(); FHP_RET = op(true); fhClose(); document.body.isConnected = true; FHP_RET = document.body; fhClose(); FHP_RET = null; fhClose();"
                "R.h = H; R.n = n;", extra="let mainView = 'time', kbHold = () => {};")
        self.assertEqual(r, {"h": ['.mvb[data-mv="time"]'], "n": 1})

    def test_note_keeps_words_whole(self):
        # Korean breaks between any two letters without keep-all; anywhere still splits a token that overflows
        with open(os.path.join(ROOT, "web", "css", "85e-filehist.css"), encoding="utf-8") as f:
            rule = re.search(r"\.fhp \.fhnote\{([^}]*)\}", f.read()).group(1)
        self.assertIn("word-break:keep-all", rule)
        self.assertIn("overflow-wrap:anywhere", rule)


if __name__ == "__main__":
    unittest.main()
