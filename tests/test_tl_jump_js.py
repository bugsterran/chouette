"""R4: tlJumpTo(sid, t) (web/js/75) opens the Timeline at t with that session's row flashed.
Widen-only window capped at 168 h and never saved, suffix match on data-tlt, 'nosess'/'out', cursor pinned."""
import json
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e

_HARNESS = r"""
const NOW = 1900000000;
Date.now = () => NOW * 1000;
const realST = setTimeout;
var timers = [];
setTimeout = (fn, ms) => { if(ms > 1000){ timers.push(ms); return 0; } return realST(fn, 0); };
var tlHours, tlSeq, tlBusy, tlCurT0, tlCurT1, tlCurAt, tlCurPin, tlRpOn, tlCurXY, tlJumpFl = null;
const TL_TIMEOUT_S = 90, TL_JUMP_FL_MS = 2500;
var LOG;
function el(attrs, row){ return {getAttribute: k => attrs[k], closest: s => s === '.tlr' ? row : null}; }
function mkRow(hidden){
  const cls = new Set(['tlr', 'tlrs']);
  const r = {hidden: !!hidden, classList: {contains: c => cls.has(c), add: c => cls.add(c), remove: c => cls.delete(c)},
             cls, closest: s => (s === '[hidden]' && r.hidden) ? r : null,
             getClientRects: () => r.hidden ? [] : [1],
             getBoundingClientRect: () => ({top: 140, height: 20}),
             scrollIntoView: o => LOG.scroll.push(o)};
  return r;
}
var DOM;
const wrap = {getBoundingClientRect: () => ({top: 100}),
  querySelectorAll: s => s === '.tlb.tlbs[data-tlt]' ? DOM.bars : (s === '.tlrs > .tlnm[data-tlt]' ? DOM.names : [])};
var document = {querySelector: s => s === '.tlwrap' ? wrap : null,
  querySelectorAll: s => s === '.tlr.tlrfh' ? DOM.rows.filter(r => r.cls.has('tlrfh')) : []};
function lsSet(k, v){ LOG.ls.push(k); }
function paint(){ tlCurT0 = NOW - tlHours * 3600; tlCurT1 = NOW; }
async function loadTl(force){
  LOG.load.push(tlHours);
  if(tlBusy) return;
  tlSeq++; tlBusy = true; await null; tlBusy = false; paint();
}
function setMainView(v){ LOG.mv.push(v); loadTl(true); }
function tlRpStop(){ tlRpOn = false; }
function tlCurApply(){ LOG.apply++; if(tlJumpFl) tlJumpMark(); }
async function run(o){
  tlHours = o.hours || 6; tlSeq = 0; tlBusy = !!o.busy; tlCurAt = 0; tlCurPin = false; tlRpOn = false;
  tlCurXY = [0, 0]; tlJumpFl = null; tlCurT0 = NOW - tlHours * 3600; tlCurT1 = NOW; timers = [];
  LOG = {load: [], mv: [], ls: [], scroll: [], apply: 0};
  const row = mkRow(o.hidden), other = mkRow(false);
  DOM = {rows: [row, other], bars: [], names: []};
  const tid = o.tid || ('sess:/w/p|' + o.sid);
  (o.viaName ? DOM.names : DOM.bars).push(el({'data-tlt': 'sess:/w/q|x' + o.sid}, other), el({'data-tlt': tid}, row));
  if(o.busy) realST(() => { tlBusy = false; }, 5);
  const res = await tlJumpTo(o.sid, NOW - o.ago);
  const out = {res, hours: tlHours, pin: tlCurPin, at: tlCurAt === NOW - o.ago, ls: LOG.ls.length, mv: LOG.mv,
               load: LOG.load, flash: row.cls.has('tlrfh'), otherFlash: other.cls.has('tlrfh'),
               scroll: LOG.scroll, timers: timers.slice()};
  if(o.repaint){
    const fresh = mkRow(false);
    DOM.rows.push(fresh); DOM.bars = [el({'data-tlt': tid}, fresh)];
    tlCurApply();
    out.reflash = fresh.cls.has('tlrfh');
  }
  return out;
}
(async () => {
  const R = {};
  R.widen = await run({sid: 'aaa111', ago: 30 * 3600});
  R.keep = await run({sid: 'aaa111', ago: 2 * 3600, hours: 48});
  R.cap = await run({sid: 'aaa111', ago: 10 * 86400});
  R.suffix = await run({sid: 'abc', ago: 600, tid: 'sess:/w/p|xabc'});
  R.quote = await run({sid: 'a"]b', ago: 600});
  R.hidden = await run({sid: 'aaa111', ago: 600, hidden: true});
  R.ext = await run({sid: 'pi-9', ago: 600, tid: 'ext:pi|pi-9'});
  R.name = await run({sid: 'aaa111', ago: 600, viaName: true});
  R.busy = await run({sid: 'aaa111', ago: 30 * 3600, busy: true});
  R.repaint = await run({sid: 'aaa111', ago: 600, repaint: true});
  process.stdout.write(JSON.stringify(R));
})();
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlJumpTo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = "\n".join(js_fn(n) for n in ("tlJumpRow", "tlJumpMark", "tlJumpIdle", "tlJumpTo")) + _HARNESS
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=30, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.R = json.loads(r.stdout)

    def test_r4_widens_window_and_does_not_save_it(self):
        w = self.R["widen"]
        self.assertEqual(w["res"], "ok")
        self.assertEqual(w["hours"], 31)            # ceil(30 h + 0.5)
        self.assertEqual(w["ls"], 0)                # never persisted
        self.assertEqual(w["mv"], ["time"])
        self.assertEqual(w["load"], [31])           # one fetch, already with the wider window

    def test_r4_widen_only(self):
        self.assertEqual(self.R["keep"]["hours"], 48)
        self.assertEqual(self.R["keep"]["res"], "ok")

    def test_r4_cap_168_and_out_before_window(self):
        c = self.R["cap"]
        self.assertEqual(c["hours"], 168)
        self.assertEqual(c["res"], "out")
        self.assertFalse(c["flash"])

    def test_r4_cursor_pinned_and_row_flashed(self):
        w = self.R["widen"]
        self.assertTrue(w["pin"])
        self.assertTrue(w["at"])
        self.assertTrue(w["flash"])
        self.assertFalse(w["otherFlash"])           # «|x<sid>» row is not the same session
        self.assertEqual(w["scroll"], [{"block": "center"}])
        self.assertEqual(w["timers"], [2520])       # the flash ends after 2.5 s

    def test_r4_suffix_match_only(self):
        self.assertEqual(self.R["suffix"]["res"], "nosess")
        self.assertTrue(self.R["suffix"]["pin"])    # the moment is still pinned
        self.assertEqual(self.R["quote"]["res"], "ok")   # no selector built from sid
        self.assertEqual(self.R["ext"]["res"], "ok")

    def test_r4_hidden_row_is_not_resurrected(self):
        self.assertEqual(self.R["hidden"]["res"], "nosess")
        self.assertFalse(self.R["hidden"]["flash"])

    def test_r4_session_head_without_bar_uses_name_cell(self):
        self.assertEqual(self.R["name"]["res"], "ok")

    def test_r4_in_flight_fetch_is_awaited_then_refetched_wide(self):
        b = self.R["busy"]
        self.assertEqual(b["res"], "ok")
        self.assertEqual(b["load"], [31, 31])       # first call skipped (busy), second fetches the widened window
        self.assertEqual(b["hours"], 31)

    def test_r4_repaint_keeps_flash(self):
        self.assertTrue(self.R["repaint"]["reflash"])


if __name__ == "__main__":
    unittest.main()
