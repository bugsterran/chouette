"""Source viewer «Edit» → «Save» client (web/js/81k-structure-edit.js, feature «srcedit»): save flow and gutter (R1),
409 changed → Reload (R2), «Ask the session» for live/unknown/busy and the relay cap (R3), every T() literal has a ko entry.
One node run over stubs — no server, no fetch."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e

ED_JS = os.path.join(ROOT, "web", "js", "81k-structure-edit.js")
FNS = ("mboxIn", "srcEdOn", "srcEdDirty", "srcEdGutter", "srcEdMode", "srcEdErr", "srcEdCount", "srcEdOver", "srcEdTo", "srcEdRelay",
       "srcEdKey", "srcEdStart", "srcEdBtns", "srcEdBtn", "srcEdBarHtml", "srcEdPrevHtml", "srcEdHold", "srcEdPost", "srcEdFail",
       "srcEdSave", "srcEdConfirm", "srcEdAsk", "srcEdAct", "srcEdDoneHtml", "srcEdUnsaved", "srcEdEsc", "strPopClose", "srcEdThread")

HARNESS = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = s => s, TE = r => String((r && (r.err || r.why)) || r || ''), fetchErrMsg = () => 'check the server', softErr = () => {};
const diffHtml = s => '<i>' + esc(s) + '</i>', agLang = () => 'none';
const SE_RELAY_MAX = 19000;
let srcEdSeq = 0, FEATS = {srcedit: true}, SESS = [], paints = 0, calls = [], reply = null;
const strTreeFc = {};
const strPopPaint = () => { paints++; }, strPopDoc = () => ({ querySelector: () => null });
const strSrcGo = () => {}, strSrcMove = () => {};
let strPop = null, strWin = null, mainView = 'x', closed = 0;
const paintStruct = () => {}, document = { body: { classList: { remove: () => { closed++; } } } };
async function postJSON(url, body){ calls.push({url, body}); if(url === '/api/dm') return {ok: true}; return reply(body); }
const SHA = 'a'.repeat(64);
function fresh(){
  for(const k in strTreeFc) delete strTreeFc[k];
  strTreeFc['/r\nsrc/a.py'] = {ok: true, text: 'x = 1\n', sha: SHA, edit: {ok: true, why: ''}};
  calls.length = 0;
  const q = {p: '/r', file: 'src/a.py', line: 0, nav: {b: [], f: []}, fold: null};
  srcEdStart(q);
  return q;
}
const err = (status, body) => { const e = new Error('x'); e.status = status; e.body = body; return e; };
(async () => {
  const R = {};
  // R1: line-number gutter, one number per textarea line
  R.gut = ['', 'a', 'a\nb\nc', 'a\n', '\n\n'].map(t => [t.split('\n').length, srcEdGutter(t).split('\n').length, srcEdGutter(t).split('\n').pop()]);
  // «Edit» button: feature gate (fail closed) and the server's reason as tooltip
  let q = fresh();
  R.btnOn = srcEdBtn({p: '/r', file: 'src/a.py'});
  strTreeFc['/r\nsrc/b.py'] = {ok: true, text: '', sha: '', edit: {ok: false, why: 'Mixed line endings cannot be edited here'}};
  R.btnNo = srcEdBtn({p: '/r', file: 'src/b.py'});
  FEATS = {}; R.btnUnknown = srcEdBtn({p: '/r', file: 'src/a.py'});
  FEATS = {srcedit: false}; R.btnOff = srcEdBtn({p: '/r', file: 'src/a.py'});
  const qo = {p: '/r', file: 'src/a.py'}; srcEdStart(qo); R.startOff = !!qo.edit;
  FEATS = {srcedit: true};
  // R1: dry preview, then confirm writes (dry false), drops the cached file and shows the saved line
  q = fresh(); q.edit.text = 'x = 2\n';
  reply = b => b.dry ? {ok: true, diff: '--- a\n+++ b\n-x = 1\n+x = 2\n', base: SHA, live: []} : {ok: true, backup: '/bak/srcedit-a.py'};
  await srcEdSave(q);
  R.prevMode = q.edit.mode; R.prevAsk = q.edit.ask; R.dry = calls[0].body;
  R.prevHtml = srcEdPrevHtml(q.edit);
  await srcEdConfirm(q);
  R.run = calls[1].body; R.afterEdit = q.edit; R.cacheGone = !('/r\nsrc/a.py' in strTreeFc); R.done = srcEdDoneHtml(q);
  // unchanged text: nothing posted
  q = fresh(); await srcEdSave(q); R.sameCalls = calls.length; R.sameBar = q.edit.bar;
  // R2: 409 changed on confirm → back to edit with the Reload bar; the text stays until Reload is pressed
  q = fresh(); q.edit.text = 'y\n';
  reply = b => { if(b.dry) return {ok: true, diff: '+y', base: SHA, live: []}; throw err(409, {ok: false, err: 'changed', changed: true}); };
  await srcEdSave(q); await srcEdConfirm(q);
  R.chMode = q.edit.mode; R.chBar = srcEdBarHtml(q.edit.bar, null); R.chText = q.edit.text;
  R.chErr = srcEdErr(err(409, {changed: true})).kind;
  R.noChange = srcEdErr(err(400, {ok: false, err: 'no change'})).kind;
  srcEdAct(q, 'reload'); R.reloaded = [q.edit, '/r\nsrc/a.py' in strTreeFc];
  // R3: mode is «ask» for live, unknown (null / missing) and 409 busy; «save» only for an explicit empty list
  R.modes = [srcEdMode({live: [{sid: 's'}]}), srcEdMode({live: null}), srcEdMode({}), srcEdMode(null),
             srcEdMode({live: [], busy: null}), srcEdMode({live: [], busy: true}), srcEdMode({live: []})];
  R.busyErr = [srcEdErr(err(409, {busy: null, live: null})), srcEdErr(err(409, {busy: true, live: [{sid: 's1', mbox: 'm1'}]}))];
  // R3: live in dry → ask preview; confirm never posts; ask posts the relay DM only on its click
  SESS = [{sid: 's1', cwd: '/r/src', state: 'work', mbox: 'm1', mboxSrc: 'identity', project: 'r'}];
  q = fresh(); q.edit.text = 'z\n';
  reply = b => ({ok: true, diff: '-x = 1\n+z', base: SHA, live: [{sid: 's1', mbox: 'm1', project: 'r'}]});
  await srcEdSave(q);
  R.askMode = q.edit.ask; R.askHtml = srcEdPrevHtml(q.edit);
  const n0 = calls.length; await srcEdConfirm(q); R.confirmPosts = calls.length - n0;
  await srcEdAsk(q); R.dm = calls[calls.length - 1];
  // unknown liveness (live null) with no mailbox anywhere → ask, button disabled
  SESS = [];
  q = fresh(); q.edit.text = 'z\n';
  reply = b => ({ok: true, diff: '+z', base: SHA, live: null});
  await srcEdSave(q); R.unkAsk = q.edit.ask; R.unkHtml = srcEdPrevHtml(q.edit);
  // run 409 busy → the preview switches to ask, using the server's live list
  SESS = [{sid: 's2', cwd: '/r', state: 'idle', mbox: 'm2', mboxSrc: 'identity'}];
  q = fresh(); q.edit.text = 'w\n';
  reply = b => { if(b.dry) return {ok: true, diff: '+w', base: SHA, live: []}; throw err(409, {ok: false, err: 'busy', busy: true, live: [{sid: 's2', mbox: 'm2'}]}); };
  await srcEdSave(q); R.preBusy = q.edit.ask; await srcEdConfirm(q); R.postBusy = [q.edit.ask, q.edit.mode]; R.busyHtml = srcEdPrevHtml(q.edit);
  // R3: relay cap
  R.relaySmall = srcEdRelay('/r', 'a.py', '+x', false);
  R.relayBig = srcEdRelay('/r', 'a.py', '+' + 'x'.repeat(19000), false).ok;
  R.relayCut = srcEdRelay('/r', 'a.py', '+x', true).ok;
  q.edit.prev.diff = '+' + 'x'.repeat(19500); R.bigHtml = srcEdPrevHtml(q.edit);
  const n1 = calls.length; await srcEdAsk(q); R.bigPosts = calls.length - n1;
  // unsaved edits hold a file switch; a clean edit is dropped silently
  q = fresh(); R.holdClean = [srcEdHold(q, {file: 'b.py'}), q.edit];
  q = fresh(); q.edit.text = 'dirty'; R.holdDirty = [srcEdHold(q, {file: 'b.py'}), q.edit.pend, srcEdBarHtml(null, q.edit.pend)];
  R.holdSame = srcEdHold(q, {file: 'src/a.py'});
  // a late reply for a cancelled edit is dropped
  q = fresh(); q.edit.text = 'late\n'; let rel; reply = () => new Promise(r => { rel = r; });
  const pend = srcEdSave(q); q.edit = null; rel({ok: true, diff: '+late', live: []}); await pend; R.late = q.edit;
  // R1 (preview + confirm): text typed while the dry request is in flight is not written; the write posts the previewed text
  q = fresh(); q.edit.text = 'shown\n'; let relDry;
  reply = b => b.dry ? new Promise(r => { relDry = r; }) : {ok: true, backup: '/bak/x'};
  const pdry = srcEdSave(q); R.runDuring = q.edit.run; q.edit.text = 'typed later\n';
  relDry({ok: true, diff: '+shown', base: SHA, live: []}); await pdry;
  R.prevText = q.edit.prev.text; await srcEdConfirm(q); R.wrote = calls[calls.length - 1].body;
  // R1: Esc / close with unsaved edits asks inline (strPop stays); second Esc keeps editing; «Discard edits» then closes
  q = fresh(); strPop = {tree: q}; closed = 0;
  strPopClose(); R.escClean = [strPop, closed];                       // no edits: closes as before
  q = fresh(); q.edit.text = 'dirty'; strPop = {tree: q}; closed = 0;
  R.esc1 = [srcEdEsc(strPop), !!q.edit.pend.close, srcEdBarHtml(null, q.edit.pend)];
  R.esc2 = [srcEdEsc(strPop), q.edit.pend];
  strPopClose(); R.closeHeld = [!!strPop, closed, !!q.edit.pend.close];
  srcEdAct(q, 'discard'); R.closeDone = [strPop, closed, q.edit];
  R.escNoEdit = srcEdEsc({tree: {p: '/r', file: 'x'}});
  process.stdout.write(JSON.stringify(R));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SrcEditJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = "\n".join(js_fn(f) for f in FNS) + "\n" + HARNESS
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=30, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_r1_gutter_count_equals_lines(self):
        for lines, nums, last in self.R["gut"]:
            self.assertEqual(lines, nums)
            self.assertEqual(int(last), lines)

    def test_r1_edit_button_gate(self):
        self.assertIn('data-srb="edit:1"', self.R["btnOn"])
        self.assertNotIn("disabled", self.R["btnOn"])
        self.assertIn("disabled", self.R["btnNo"])
        self.assertIn("Mixed line endings", self.R["btnNo"])
        self.assertEqual(self.R["btnUnknown"], "")
        self.assertEqual(self.R["btnOff"], "")
        self.assertFalse(self.R["startOff"])

    def test_r1_preview_then_confirm(self):
        self.assertEqual(self.R["prevMode"], "prev")
        self.assertFalse(self.R["prevAsk"])
        self.assertEqual(self.R["dry"], {"path": "/r", "file": "src/a.py", "text": "x = 2\n", "base": "a" * 64, "dry": True})
        self.assertIn('data-se="confirm"', self.R["prevHtml"])
        self.assertNotIn('data-se="ask"', self.R["prevHtml"])
        self.assertIn("+1", self.R["prevHtml"])
        self.assertEqual(self.R["run"]["dry"], False)
        self.assertEqual(self.R["run"]["base"], "a" * 64)
        self.assertIsNone(self.R["afterEdit"])
        self.assertTrue(self.R["cacheGone"])
        self.assertIn("/bak/srcedit-a.py", self.R["done"])
        self.assertEqual(self.R["sameCalls"], 0)
        self.assertEqual(self.R["sameBar"], {"kind": "same"})
        self.assertEqual(self.R["noChange"], "same")         # server 400 «no change» is a note, not an error

    def test_r2_changed_shows_reload(self):
        self.assertEqual(self.R["chErr"], "changed")
        self.assertEqual(self.R["chMode"], "edit")
        self.assertIn('data-se="reload"', self.R["chBar"])
        self.assertIn("File changed on disk since you opened it", self.R["chBar"])
        self.assertEqual(self.R["chText"], "y\n")          # kept until Reload
        self.assertEqual(self.R["reloaded"], [None, False])

    def test_r3_mode_ask_for_live_unknown_busy(self):
        self.assertEqual(self.R["modes"], ["ask", "ask", "ask", "ask", "ask", "ask", "save"])
        self.assertEqual(self.R["busyErr"][0]["kind"], "busy")
        self.assertIsNone(self.R["busyErr"][0]["busy"])
        self.assertEqual(self.R["busyErr"][1]["live"], [{"sid": "s1", "mbox": "m1"}])
        self.assertTrue(self.R["askMode"])
        self.assertNotIn('data-se="confirm"', self.R["askHtml"])
        self.assertIn('data-se="ask"', self.R["askHtml"])
        self.assertIn("m1", self.R["askHtml"])
        self.assertEqual(self.R["confirmPosts"], 0)
        dm = self.R["dm"]
        self.assertEqual(dm["url"], "/api/dm")
        self.assertEqual((dm["body"]["to"], dm["body"]["sid"], dm["body"]["relay"], dm["body"]["thread"]), ("m1", "s1", True, "srcedit:a.py"))
        self.assertIn("src/a.py", dm["body"]["body"])
        self.assertIn("+z", dm["body"]["body"])
        self.assertTrue(self.R["unkAsk"])
        self.assertRegex(self.R["unkHtml"], r'data-se="ask" class=on disabled')
        self.assertFalse(self.R["preBusy"])
        self.assertEqual(self.R["postBusy"], [True, "prev"])
        self.assertIn("m2", self.R["busyHtml"])

    def test_r3_relay_cap(self):
        self.assertTrue(self.R["relaySmall"]["ok"])
        self.assertLessEqual(len(self.R["relaySmall"]["text"]), 19000)
        self.assertFalse(self.R["relayBig"])
        self.assertFalse(self.R["relayCut"])
        self.assertIn("Too large to relay", self.R["bigHtml"])
        self.assertRegex(self.R["bigHtml"], r'data-se="ask" class=on disabled')
        self.assertEqual(self.R["bigPosts"], 0)

    def test_r1_unsaved_switch_asks(self):
        self.assertEqual(self.R["holdClean"], [False, None])
        held, pend, bar = self.R["holdDirty"]
        self.assertTrue(held)
        self.assertEqual(pend["file"], "b.py")
        self.assertIn('data-se="discard"', bar)
        self.assertFalse(self.R["holdSame"])
        self.assertIsNone(self.R["late"])

    def test_r1_confirm_writes_the_previewed_text(self):
        self.assertEqual(self.R["runDuring"], 1)                   # srcEdPaint makes the textarea read-only while set
        self.assertEqual(self.R["prevText"], "shown\n")
        self.assertEqual((self.R["wrote"]["dry"], self.R["wrote"]["text"]), (False, "shown\n"))
        with open(ED_JS, encoding="utf-8") as fh:
            self.assertIn("ta.readOnly = !!E.run", fh.read())

    def test_r1_focus_ring_on_wrapper_not_textarea(self):
        with open(os.path.join(ROOT, "web", "css", "75c-structure-edit.css"), encoding="utf-8") as fh:
            css = fh.read()
        m = re.search(r"\.sedw \.sedt:focus,\.sedw \.sedt:focus-visible\{([^}]*)\}", css)
        self.assertIsNotNone(m)
        self.assertIn("outline:none!important", m.group(1))      # beats 95-focus's !important textarea outline
        m = re.search(r"\.sedw:focus-within\{([^}]*)\}", css)
        self.assertIsNotNone(m)
        self.assertRegex(m.group(1), r"(^|;)border-color:var\(--nx-info")   # shorthand = all four sides
        self.assertIn("box-shadow:0 0 0 1px", m.group(1))
        self.assertNotRegex(css, r"border-left(-color)?\s*:")    # no left colour stripe

    def test_r1_esc_and_close_ask_before_discarding(self):
        self.assertEqual(self.R["escClean"], [None, 1])
        held, is_close, bar = self.R["esc1"]
        self.assertTrue(held)
        self.assertTrue(is_close)
        self.assertIn("Discard the unsaved edits and close?", bar)
        self.assertIn('data-se="discard"', bar)
        self.assertEqual(self.R["esc2"], [True, None])            # second Esc = keep editing
        self.assertEqual(self.R["closeHeld"], [True, 0, True])
        self.assertEqual(self.R["closeDone"], [None, 1, None])
        self.assertFalse(self.R["escNoEdit"])
        show = js_fn("strPopShow")                                  # child-window Esc and close button go through the same guard
        self.assertRegex(show, r"if\(srcEdEsc\(w\._sp\)\)\{[^}]*return; \}\s*w\.close\(\);")
        self.assertIn("'beforeunload'", show)
        self.assertIn("srcEdUnsaved(w._sp)", show)

    def test_r1_r3_t_literals_have_ko(self):
        with open(ED_JS, encoding="utf-8") as fh:
            src = fh.read()
        lits = sorted(set(re.findall(r"\bT\('((?:[^'\\]|\\.)*)'\)", src)))
        self.assertGreater(len(lits), 15)
        self.assertNotIn("uiConfirm(", src)                # the popup may be a child window
        js = ("import('node:url').then(u => import(u.pathToFileURL(%s).href)).then(m => { const ko = m.loadI18n().I18N.ko;"
              " process.stdout.write(JSON.stringify(%s.filter(k => !Object.prototype.hasOwnProperty.call(ko, k)))); })"
              % (json.dumps(os.path.join(ROOT, "scripts", "i18n_flip.mjs")), json.dumps(lits)))
        r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=30, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [])


if __name__ == "__main__":
    unittest.main()
