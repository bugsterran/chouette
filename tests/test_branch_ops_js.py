"""Branch operations toolbar (web/js/89c-branch-ops.js, feature «gitops»): merged mark (R1), selected-branch toolbar,
preview + confirm before a run (R2), «Ask the session» for a busy/unknown work folder and the DM only after confirm (R3),
push confirm names remote + branch and no forbidden flag string in the client (R4), every T() literal has a ko entry."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e

OPS_JS = os.path.join(ROOT, "web", "js", "89c-branch-ops.js")
FNS = ("brNorm", "brWtFind", "brOpsOn", "brFetchNote", "brPanBody", "brWtOfSess", "brWtSess", "brSgHtml", "brFetchStale", "brTreeModel", "brTreeOpen", "brTreeHtml",
       "mboxIn", "brOpsWt", "brOpsLive", "brOpsMode", "brOpsTo", "brOpsAskWhy", "brOpsBtn", "brOpsLiveHtml", "brOpsSelB",
       "brOpsSha", "brOpsMark", "brOpsFetchBtn", "brOpsPushTo", "brOpsSelRow", "brOpsStateSync", "brOpsConfHtml", "brOps", "brOpsDetHtml", "brOpsInDet", "brOpsDetStale", "brWtTick", "brMsg",
       "brOpsLastHtml", "brOpsAskParams", "brOpsAsk", "brOpsAskText", "brOpsBusy", "brOpsIsBusy", "brOpsErr", "brOpsGo", "brOpsPaint", "brOpsFocus")

HARNESS = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = s => s, agoAt = () => '1h', strShort = p => p.slice(p.lastIndexOf('/') + 1), lsSetJson = () => {};
const BROPS_WT = new Set(['switch', 'merge', 'rebase', 'pull', 'stash', 'abort']), BROPS_BUSY_MS = 120000, BROPS_KINDS = ['merge', 'rebase', 'stashpop'];
let FEATS = {gitops: true}, brWu = '', BROPS, BR, SESS, STATE_IN, brRepo = '/r', brSel = '', brMerge = true, brTreeSt = {}, brDet = null, mainView = 'x';
const brTreeLoad = () => {}, brWtHtml = () => '', brDetHtml = () => '<div class=brdh></div>', loadBr = () => {};
const BR_ERRS = {}, TV = j => j.msg;
let brWtOrd, brPanLast = '', hover = false, pane = null, paints = 0;
const brPanPaint = () => { paints++; brPanLast = brPanBody(); };
const notes = [], calls = [], confirms = [];
let confirmAns = true, opReply = null;
const note = m => notes.push(m);
const uiConfirm = (t, o) => { confirms.push({t, body: o.body}); return Promise.resolve(confirmAns); };
const uiPrompt = () => Promise.resolve('x');
const document = { getElementById: id => id === 'brpan' ? pane : null };
async function postJSON(url, body){
  calls.push({url, body});
  if(url === '/api/dm') return {ok: true};
  return opReply(body);
}
function reset(){
  BROPS = { sel: null, busy: {}, act: {}, run: '', last: null, det: '', st: null, stFor: null, stSeq: 0, noff: true, pullMerge: false };
  BR = { ok: true, cwd: '/r', head: 'main', detached: false, remote: [{name: 'origin'}],
         worktrees: [{path: '/r', branch: 'main', main: true}],
         branches: [{name: 'main', kind: 'local', sha: 'aaa', upstream: 'origin/main'},
                    {name: 'feat', kind: 'local', sha: 'bbb', merged: true},
                    {name: 'wip', kind: 'local', sha: 'ccc', merged: false},
                    {name: 'origin/main', kind: 'remote', sha: 'aaa'}] };
  SESS = []; STATE_IN = true; calls.length = 0; notes.length = 0; confirms.length = 0; confirmAns = true;
  opReply = b => b.op === 'state' ? new Promise(() => {}) : b.dry ? {ok: true, cmd: "git -C '/r' x", target: '/r', live: [], token: 'tk'}
    : {ok: true, rc: 0, tail: 'done'};
}
const live = (state, mbox) => ({sid: 's1', cwd: '/r', state: state, mbox: mbox || '', mboxSrc: mbox ? 'identity' : '', project: 'r'});
(async () => {
  const out = {};
  reset();
  // feature gate: off and not-yet-known ({}) both render nothing from 89c and post nothing
  BROPS.sel = {repo: '/r', name: 'feat', kind: 'local', sha: 'bbb'};
  out.gate = {};
  for(const [k, f] of [['off', {gitops: false}], ['unknown', {}], ['on', {gitops: true}]]){
    FEATS = f; BROPS.stFor = null; calls.length = 0;
    const tree = brTreeHtml(); brDet = {sha: 'bbb'}; const det = brPanBody(); brDet = null;
    out.gate[k] = {mark: tree.includes('class=brmd'), bar: tree.includes('brops'), det: det.includes('brops'),
                   fetch: brFetchNote(), state: calls.filter(c => c.body && c.body.op === 'state').length};
  }
  FEATS = {gitops: true}; reset();
  // work folder from a repo subfolder resolves to its worktree root
  BR.cwd = '/r/sub/dir'; BR.worktrees.push({path: '/r/.claude/worktrees/x', branch: 'x'});
  out.wtSub = brOpsWt();
  BR.cwd = '/r/.claude/worktrees/x/a'; out.wtNested = brOpsWt();
  BR.cwd = '/elsewhere'; out.wtNone = brOpsWt();
  reset();
  out.mark = [brOpsMark({merged: true}, false), brOpsMark({merged: false}, false), brOpsMark({}, false), brOpsMark({merged: true}, true)];
  out.tree = brTreeHtml();
  // toolbar only for the selected branch
  out.noSel = brOps();
  BROPS.sel = {repo: '/r', name: 'feat', kind: 'local', sha: 'bbb'};
  out.selFeat = brOps();
  BROPS.sel = {repo: '/r', name: 'wip', kind: 'local', sha: 'ccc'};
  out.selWip = brOps();
  BROPS.sel = {repo: '/other', name: 'feat', kind: 'local', sha: 'bbb'};
  out.selOther = brOps();
  BROPS.sel = {repo: '/r', name: 'feat', kind: 'local', sha: 'bbb'};
  brDet = {sha: 'bbbfull'};
  out.det = brOpsInDet('<div class=brdh><b>x</b></div><p>body</p>');
  brDet = {sha: 'zzz'};
  out.detOther = brOpsInDet('<div class=brdh><b>x</b></div><p>body</p>');
  brDet = null;
  // a branch held by a main work folder the server could not name: no Switch/Delete, no worktree entry
  reset(); BROPS.sel = {repo: '/r', name: 'feat', kind: 'local', sha: 'bbb'}; BR.worktrees = [{path: '/r-wt', branch: 'main'}];
  out.notHeld = brOps(); BR.wtHeld = 'feat'; out.held = brOps();
  // the main entry is the submodule's folder, so its session is linked to it
  reset(); BR.worktrees = [{path: '/super/sub', branch: 'main', main: true}];
  SESS = [{sid: 'in', cwd: '/super/sub/pkg', wt: {root: '/super/sub'}, state: 'tool'}, {sid: 'up', cwd: '/super', wt: {root: '/super'}, state: 'tool'}];
  out.subSess = (brWtSess('/super/sub') || []).map(s => s.sid);
  reset();
  // label switch: run / live / unknown / done / 409 busy
  out.mode = {};
  out.mode.none = brOpsMode('merge', '/r');
  SESS = [live('tool')]; out.mode.live = brOpsMode('merge', '/r');
  SESS = [live('unknown')]; out.mode.unknownState = brOpsMode('merge', '/r');
  SESS = [live('done')]; out.mode.done = brOpsMode('merge', '/r');
  SESS = [Object.assign(live('tool'), {cwd: '/elsewhere'})]; out.mode.other = brOpsMode('merge', '/r');
  STATE_IN = false; SESS = []; out.mode.notLoaded = brOpsMode('merge', '/r'); out.mode.fetchNotLoaded = brOpsMode('fetch', '');
  out.btnUnknown = brOpsBtn('brop-t', 'merge', {}, 'Merge', '/r');
  STATE_IN = true; SESS = [live('tool')];
  out.btnNoMbox = brOpsBtn('brop-t', 'merge', {}, 'Merge', '/r');
  SESS = [live('tool', 'bob')];
  out.btnAsk = brOpsBtn('brop-t', 'merge', {}, 'Merge', '/r');
  SESS = [];
  out.btnRun = brOpsBtn('brop-t', 'merge', {}, 'Merge', '/r');
  // DM only after confirm
  confirmAns = false; calls.length = 0;
  out.askNo = [await brOpsAsk('merge', '/r', 'text', [live('tool', 'bob')]), calls.slice()];
  confirmAns = true; calls.length = 0;
  out.askYes = [await brOpsAsk('merge', '/r', 'text', [live('tool', 'bob')]), calls.slice()];
  // run flow: dry -> confirm -> run with the token
  reset(); brOps();
  calls.length = 0;
  await brOpsGo('brop-pull');
  out.runFlow = {calls: calls.slice(), confirms: confirms.slice()};
  // run flow cancelled: nothing after the dry call
  reset(); brOps(); calls.length = 0; confirmAns = false;
  await brOpsGo('brop-pull');
  out.runCancel = calls.slice();
  // dry reports a live session: ask flow, never the run call
  reset(); brOps(); calls.length = 0; confirmAns = true;
  opReply = b => b.dry ? {ok: true, cmd: "git -C '/r' merge", target: '/r', live: [{sid: 's9', mbox: 'ann', project: 'r'}], token: 't'} : {ok: true};
  BROPS.sel = {repo: '/r', name: 'feat', kind: 'local', sha: 'bbb'}; brOps();
  await brOpsGo('brop-b-merge');
  out.dryLive = calls.slice();
  // 409 busy on the run call switches the button
  reset(); brOps(); calls.length = 0;
  opReply = b => { if(b.dry) return {ok: true, cmd: 'c', target: '/r', live: [], token: 't'};
    const e = new Error('busy'); e.status = 409; e.body = {busy: [{sid: 's2', mbox: 'cy', project: 'r'}]}; throw e; };
  await brOpsGo('brop-pull');
  out.busy409 = [brOpsMode('pull', '/r'), brOps().indexOf('Ask the session: Pull main') >= 0];
  // 409 busy with an unknown list (null) still switches the button
  reset(); brOps(); calls.length = 0;
  opReply = b => { if(b.dry) return {ok: true, cmd: 'c', target: '/r', live: [], token: 't'};
    const e = new Error('busy'); e.status = 409; e.body = {ok: false, err: 'busy', busy: null}; throw e; };
  await brOpsGo('brop-pull');
  out.busyNull = brOpsMode('pull', '/r');
  // dry `live: null` (server cannot tell): never the run call or a confirm to run
  reset(); SESS = [live('tool', 'bob')]; STATE_IN = true; SESS = []; brOps(); calls.length = 0; confirms.length = 0;
  opReply = b => b.dry ? {ok: true, cmd: 'c', target: '/r', live: null, token: 't', r3: true} : {ok: true};
  await brOpsGo('brop-pull');
  out.liveNull = calls.filter(c => c.url === '/api/git/op').map(c => c.body.dry);
  // push confirm names remote + branch
  reset(); BROPS.sel = {repo: '/r', name: 'main', kind: 'local', sha: 'aaa'}; brOps(); confirms.length = 0;
  opReply = b => b.op === 'state' ? new Promise(() => {}) : b.dry ? {ok: true, cmd: 'c', target: 'origin/main', live: [], token: 't'} : {ok: true};
  await brOpsGo('brop-b-push');
  out.push = [BROPS.act['brop-b-push'], confirms.slice()];
  // a refused operation shows the server's reason only
  reset(); brOps(); notes.length = 0;
  opReply = b => { const e = new Error('HTTP 400'); e.status = 400; e.body = {ok: false, err: 'nothing to do here'}; throw e; };
  await brOpsGo('brop-pull');
  out.refused = notes.slice();
  // details open: the result row shows there, and only on the commit the operation ended on
  reset(); BROPS.sel = {repo: '/r', name: 'feat', kind: 'local', sha: 'bbb'}; brDet = {sha: 'bbb'}; brOps();
  await brOpsGo('brop-b-merge');
  out.detDone = brPanBody(); brDet = {sha: 'ccc'}; out.detDoneOther = brPanBody(); brDet = null; out.listDone = brPanBody();
  // poll with details open: repaint only when the rows change, never while hovered
  reset(); mainView = 'br'; pane = {matches: () => hover}; SESS = [live('tool', 'bob')];
  BROPS.sel = {repo: '/r', name: 'feat', kind: 'local', sha: 'bbb'}; brDet = {sha: 'bbb'}; brPanPaint();
  const step = () => { const n = paints; brWtTick({}); return paints - n; }, asks = () => brPanLast.includes('Ask the session');
  out.tick = [asks(), step()]; SESS = []; hover = true; out.tick.push(step()); hover = false; out.tick.push(step(), asks(), step());
  FEATS = {gitops: false}; out.tick.push(step());
  process.stdout.write(JSON.stringify(out));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class BranchOps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = HARNESS + "\n" + "\n".join(js_fn(n) for n in FNS)
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=30, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    # R1
    def test_r1_merged_mark(self):
        m = self.R["mark"]
        self.assertIn("merged", m[0])
        self.assertEqual(m[1:], ["", "", ""])   # not merged, unknown, HEAD itself: no mark
        tree = self.R["tree"]
        self.assertEqual(tree.count("class=brmd"), 1)
        self.assertIn('data-bn="feat"', tree)

    def test_R2_held_branch_no_switch_delete(self):
        for op in ("switch", "delete"):
            self.assertIn('data-gop="%s"' % op, self.R["notHeld"])
            self.assertNotIn('data-gop="%s"' % op, self.R["held"])
        self.assertIn('data-gop="merge"', self.R["held"])

    def test_R2_session_links_to_real_folder(self):
        self.assertEqual(self.R["subSess"], ["in"])

    def test_r1_toolbar_only_for_selected_branch(self):
        self.assertNotIn("brops-b", self.R["noSel"])
        self.assertIn("brops-w", self.R["noSel"])
        self.assertIn("brops-b", self.R["selFeat"])
        self.assertIn("<b>feat</b>", self.R["selFeat"])
        self.assertNotIn("brops-b", self.R["selOther"])
        self.assertIn('data-gop="delete"', self.R["selFeat"])     # merged
        self.assertNotIn('data-gop="delete"', self.R["selWip"])   # not merged: never offered
        self.assertIn("brops-b", self.R["det"])
        self.assertTrue(self.R["det"].startswith("<div class=brdh><b>x</b></div><div class=\"brops brops-b\""))
        self.assertNotIn("brops-b", self.R["detOther"])

    def test_feature_gate_fail_closed(self):
        g = self.R["gate"]
        for k in ("off", "unknown"):
            self.assertEqual((g[k]["mark"], g[k]["bar"], g[k]["det"], g[k]["state"]), (False, False, False, 0), k)
            self.assertIn("data-fcp=", g[k]["fetch"])     # copy-only «fetch cmd» comes back
            self.assertNotIn("data-gop", g[k]["fetch"])
        self.assertEqual((g["on"]["mark"], g["on"]["bar"], g["on"]["det"], g["on"]["state"]), (True, True, True, 1))
        self.assertIn('data-gop="fetch"', g["on"]["fetch"])

    def test_work_folder_from_subfolder(self):
        self.assertEqual(self.R["wtSub"], "/r")
        self.assertEqual(self.R["wtNested"], "/r/.claude/worktrees/x")
        self.assertEqual(self.R["wtNone"], "/elsewhere")   # no match: sent as is, the server resolves the toplevel

    # R2
    def test_r2_preview_confirm_then_run_with_token(self):
        f = self.R["runFlow"]
        ops = [c["body"] for c in f["calls"] if c["url"] == "/api/git/op"]
        self.assertEqual([o["dry"] for o in ops], [True, False])
        self.assertEqual(ops[1]["token"], "tk")
        self.assertEqual(ops[1]["wt"], "/r")
        self.assertEqual(len(f["confirms"]), 1)
        self.assertIn("git -C '/r' x", f["confirms"][0]["body"])
        self.assertIn("/r", f["confirms"][0]["body"])
        self.assertEqual([c["body"]["dry"] for c in self.R["runCancel"]], [True])

    # R3
    def test_r3_label_switches(self):
        m = self.R["mode"]
        self.assertEqual(m["none"], "run")
        self.assertEqual(m["live"], "ask")
        self.assertEqual(m["unknownState"], "ask")   # unknown is live
        self.assertEqual(m["done"], "run")
        self.assertEqual(m["other"], "run")
        self.assertEqual(m["notLoaded"], "ask")      # unknown liveness never yields Run
        self.assertEqual(m["fetchNotLoaded"], "run") # R2 op: no work-folder change
        self.assertIn("Ask the session: Merge", self.R["btnUnknown"])
        self.assertIn(" disabled", self.R["btnUnknown"])
        self.assertIn(" disabled", self.R["btnNoMbox"])
        self.assertIn("no mailbox", self.R["btnNoMbox"])
        self.assertIn("data-gmode=ask", self.R["btnAsk"])
        self.assertNotIn(" disabled", self.R["btnAsk"])
        self.assertIn("data-gmode=run", self.R["btnRun"])

    def test_r3_dm_only_after_confirm(self):
        ok, calls = self.R["askNo"]
        self.assertFalse(ok)
        self.assertEqual(calls, [])
        ok, calls = self.R["askYes"]
        self.assertTrue(ok)
        self.assertEqual(len(calls), 1)
        b = calls[0]["body"]
        self.assertEqual(calls[0]["url"], "/api/dm")
        self.assertEqual((b["to"], b["relay"], b["sid"], b["thread"]), ("bob", True, "s1", "git:merge"))

    def test_r3_dry_live_asks_instead_of_running(self):
        c = self.R["dryLive"]
        self.assertEqual([x["url"] for x in c], ["/api/git/op", "/api/dm"])
        self.assertEqual(c[1]["body"]["to"], "ann")
        self.assertIn("git -C '/r' merge", c[1]["body"]["body"])

    def test_r3_busy_409_switches_button(self):
        self.assertEqual(self.R["busy409"], ["ask", True])
        self.assertEqual(self.R["busyNull"], "ask")

    def test_r3_server_live_unknown_never_runs(self):
        self.assertEqual(self.R["liveNull"], [True])

    def test_refusal_shows_only_the_reason(self):
        self.assertEqual(self.R["refused"], ["Could not run: nothing to do here"])

    def test_result_row_in_commit_details(self):
        self.assertIn("class=\"brops bropr\"", self.R["detDone"])
        self.assertNotIn("bropr", self.R["detDoneOther"])
        self.assertIn("bropr", self.R["listDone"])

    def test_poll_updates_ops_rows_in_commit_details(self):
        # [asks, unchanged, hovered, session ended, asks, unchanged, feature off]
        self.assertEqual(self.R["tick"], [True, 0, 0, 1, False, 0, 0])

    # R4
    def test_r4_push_confirm_names_target(self):
        act, confirms = self.R["push"]
        self.assertEqual(act["p"], {"remote": "origin", "branch": "main", "dst": "main", "upstream": False})
        self.assertIn("main", confirms[0]["t"])
        self.assertIn("origin/main", confirms[0]["t"])

    def test_r4_no_forbidden_strings(self):
        with open(OPS_JS, encoding="utf-8") as fh:
            src = fh.read()
        for bad in ("--force", " -D", "reset --hard"):
            self.assertNotIn(bad, src)

    def test_t_literals_have_ko(self):
        with open(OPS_JS, encoding="utf-8") as fh:
            lits = sorted(set(re.findall(r"\bT\('((?:[^'\\]|\\.)*)'\)", fh.read())))
        self.assertGreater(len(lits), 20)
        js = ("import('node:url').then(u => import(u.pathToFileURL(%s).href)).then(m => { const ko = m.loadI18n().I18N.ko;"
              " process.stdout.write(JSON.stringify(%s.filter(k => !Object.prototype.hasOwnProperty.call(ko, k)))); })"
              % (json.dumps(os.path.join(ROOT, "scripts", "i18n_flip.mjs")), json.dumps(lits)))
        r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=30, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [])


if __name__ == "__main__":
    unittest.main()
