"""Pipeline list freshness (web/js/48-pipeline.js plStale/plRefresh/plLoad keep, 48b plPoll, 74c tlPlLoad) and the work popup's
state interval + stage-order refetch (35e wpPollMs/wpPollTick/wpOrderStale). Fixed clock, stubbed fetch, no live data."""
import json
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_saver_quota_js import jconst

NOW = 1_700_000_000_000

PL_BASE = r"""
var document = {hidden: false, activeElement: null, getElementById: () => null};
let mainView = 'pipe', PLMODE = 'watch', PLNEW = null, PLDRAFT = null, PLDRAG = null, PAINTS = 0, FROMPOLL = [], FETCHES = [], NEXT = null;
const PLS = {proj: '/p', data: {}, busy: {}, at: {}, g: {}, draft: null};
const plGrip = () => () => {}, fetchErrMsg = () => 'net', plPaint = fp => { PAINTS++; FROMPOLL.push(fp); }, plgKey = G => JSON.stringify(G);
const getJSON = u => { FETCHES.push(u); const n = NEXT; return n instanceof Error ? Promise.reject(n) : Promise.resolve(n); };
"""


def run_pl(body):
    src = (PL_BASE + "\n".join([jconst("PL_STALE_MS"), jconst("PL_PROJS_RETRY")] + [js_fn(f) for f in ("plEditHold", "plStale", "plRefresh", "plLoad")])
           + "\nDate.now = () => %d;\nconst R = {};\n(async () => {\n" % NOW + body
           + "\nprocess.stdout.write(JSON.stringify(R));\n})().catch(e => { console.error(e); process.exit(1); });")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def run_js(src):
    r = subprocess.run(node_e(src + "\nprocess.stdout.write(JSON.stringify(R));"), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PlFresh(unittest.TestCase):
    def test_stale_refetches_fresh_stays_cached(self):
        R = run_pl(r"""
PLS.data['/p'] = {ok: true, pipelines: [{name: 'a', stages: [{title: 'x'}]}]};
PLS.at['/p'] = Date.now() - 5000; R.fresh = plRefresh('/p', Date.now()); R.f0 = FETCHES.length;
PLS.at['/p'] = Date.now() - 31000; NEXT = {ok: true, pipelines: [{name: 'a', stages: [{title: 'x'}, {title: 'y'}]}]};
R.ch = await plRefresh('/p', Date.now()); R.f1 = FETCHES.length; R.n = PLS.data['/p'].pipelines[0].stages.length;
R.at = PLS.at['/p'] === Date.now(); R.after = plStale('/p', Date.now()); R.fp = FROMPOLL;
""")
        self.assertIsNone(R["fresh"])
        self.assertEqual([R["f0"], R["f1"], R["n"], R["ch"], R["at"], R["after"]], [0, 1, 2, True, True, False])
        # a background refresh repaints with the poll guards (caret, open <select>, focus), never as a plain repaint
        self.assertEqual(R["fp"], [True])

    def test_edit_hold_never_refetches(self):
        R = run_pl(r"""
PLS.data['/p'] = {ok: true}; PLS.at['/p'] = 0;
const t = () => plStale('/p', Date.now());
R.base = t();
PLMODE = 'edit'; R.edit = t(); R.otherProj = (PLS.data['/q'] = {ok: true}, plStale('/q', Date.now())); PLMODE = 'watch';
PLS.g['/p\nx'] = {G: {n: 2}, base: '{"n":1}'}; R.dirty = t(); PLS.g['/p\nx'].base = '{"n":2}'; R.clean = t();
PLS.diff = {}; R.diff = t(); PLS.diff = null;
PLDRAFT = {}; R.draft = t(); PLDRAFT = null;
PLS.saving = true; R.saving = t(); PLS.saving = false;
PLS.busy['/p'] = 1; R.busy = t();
""")
        self.assertEqual([R["base"], R["edit"], R["otherProj"], R["dirty"], R["clean"], R["diff"], R["draft"], R["saving"], R["busy"]],
                         [True, False, True, False, True, False, False, False, False])

    def test_failed_list_is_asked_for_again_in_edit_mode(self):
        R = run_pl(r"""
PLMODE = 'edit'; PLS.g['/p\nx'] = {G: {n: 2}, base: '{"n":1}'}; const G = PLS.g['/p\nx'];
PLS.data['/p'] = {ok: false, msg: 'net'};
PLS.at['/p'] = Date.now() - 4000; R.soon = plRefresh('/p', Date.now());
PLS.at['/p'] = Date.now() - 6000; NEXT = new Error('down'); R.fail = await plRefresh('/p', Date.now()); R.again = plStale('/p', Date.now());
PLS.at['/p'] = Date.now() - 6000; NEXT = {ok: true, pipelines: []}; R.back = await plRefresh('/p', Date.now());
R.ok = PLS.data['/p'].ok; R.draft = PLS.g['/p\nx'] === G && G.G.n === 2; R.fp = FROMPOLL;
PLS.at['/p'] = 0; R.loaded = plStale('/p', Date.now());                          // a loaded list stays held
PLS.data['/p'] = {ok: false, status: 400}; PLS.at['/p'] = Date.now() - 6000; R.refused = plStale('/p', Date.now());
PLS.at['/p'] = Date.now() - 31000; R.refusedLater = plStale('/p', Date.now());
""")
        self.assertEqual([R["soon"], R["fail"], R["again"], R["back"], R["ok"], R["draft"], R["loaded"], R["refused"], R["refusedLater"]],
                         [None, False, False, True, True, True, False, False, True])   # the same failure again repaints nothing
        self.assertTrue(all(R["fp"]))

    def test_edit_started_in_flight_is_not_overwritten(self):
        R = run_pl(r"""
const old = {ok: true, pipelines: []}; PLS.data['/p'] = old; PLS.at['/p'] = 0;
NEXT = {ok: true, pipelines: [{name: 'new'}]};
const q = plRefresh('/p', Date.now()); PLMODE = 'edit';
R.ch = await q; R.same = PLS.data['/p'] === old; R.paints = PAINTS;
""")
        self.assertEqual([R["ch"], R["same"], R["paints"]], [False, True, 0])

    def test_failed_or_unchanged_refresh_keeps_list(self):
        R = run_pl(r"""
const old = {ok: true, pipelines: [{name: 'a'}]}; PLS.data['/p'] = old; PLS.at['/p'] = 0;
NEXT = new Error('down'); R.fail = await plRefresh('/p', Date.now()); R.keptFail = PLS.data['/p'] === old;
R.retryNow = plStale('/p', Date.now());
PLS.at['/p'] = 0; NEXT = {ok: true, pipelines: [{name: 'a'}]}; R.same = await plRefresh('/p', Date.now());
R.keptSame = PLS.data['/p'] === old; R.paints = PAINTS;
""")
        self.assertEqual([R["fail"], R["keptFail"], R["retryNow"], R["same"], R["keptSame"], R["paints"]],
                         [False, True, False, False, True, 0])

    def test_explicit_force_still_stores_errors(self):
        R = run_pl(r"""
PLS.data['/p'] = {ok: true}; NEXT = new Error('down'); await plLoad('/p', true);
R.ok = PLS.data['/p'].ok; R.msg = PLS.data['/p'].msg; R.paints = PAINTS; R.fp = FROMPOLL;
""")
        self.assertEqual([R["ok"], R["msg"], R["paints"]], [False, "net", 1])   # never the browser's own English text
        self.assertFalse(R["fp"][0])   # an explicit load is a plain repaint

    def test_plpoll_refreshes_current_project_unless_draft(self):
        src = (r"""
var document = {hidden: false, getElementById: () => null};
let mainView = 'pipe'; const R = {calls: [], loads: []};
const PLS = {proj: '/p', draft: null}, PL_DRAFT_TTL = 600000;
const paintPipe = () => {}, plDraftSet = () => {}, plLoad = (p, f, k) => R.loads.push([p, f, k]), plRefresh = (p, n) => R.calls.push([p, n]);
Date.now = () => %d;
""" % NOW + js_fn("plPoll") + r"""
plPoll(); PLS.draft = {at: Date.now(), proj: '/p', cwd: ''}; plPoll();
""")
        R = run_js(src)
        self.assertEqual(R["calls"], [["/p", NOW]])
        # the draft re-list is a background refresh (keep): unchanged lists skip the repaint, edits are held, poll guards apply
        self.assertEqual(R["loads"], [["/p", True, True]])

    def test_timeline_stale_refresh_repaints_only_on_change(self):
        src = (r"""
const R = {}; let PAINTS = 0, RES = null; const TLPL_REQ = new Set(); const PLS = {data: {'/p': {ok: true}}};
const tlPlRepaint = () => PAINTS++, plLoad = () => Promise.resolve(true);
const plRefresh = () => RES;
""" + js_fn("tlPlLoad") + r"""
(async () => {
  RES = null; tlPlLoad('/p', true);
  RES = Promise.resolve(false); tlPlLoad('/p', true); await RES; await null;
  R.unchanged = PAINTS;
  RES = Promise.resolve(true); tlPlLoad('/p', true); await RES; await null;
  R.changed = PAINTS; R.req = TLPL_REQ.size;
  process.stdout.write(JSON.stringify(R)); process.exit(0);
})();
""")
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        R = json.loads(r.stdout)
        self.assertEqual([R["unchanged"], R["changed"], R["req"]], [0, 1, 0])


WP_BASE = r"""
const R = {}; let POLLS = 0; const poll = () => { POLLS++; };
const WPPL = {};
const root = (strip, hidden) => ({hidden: !!hidden, querySelector: s => strip && s.indexOf('.wplw') === 0 ? {} : null});
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WpFresh(unittest.TestCase):
    def test_popup_interval_follows_strip(self):
        src = (WP_BASE + "\n".join([jconst("WP_POLL_FAST"), "let WP_POLL_AT = 0;", js_fn("wpPollMs"), js_fn("wpPollTick")]) + r"""
R.strip = wpPollMs(root(true)); R.none = wpPollMs(root(false)); R.hidden = wpPollMs(root(true, true));
WP_POLL_AT = 1000; const t = [];
[4000, 5000, 9000, 10000].forEach(n => t.push(wpPollTick(n, root(true))));
R.fast = t; R.fastPolls = POLLS; POLLS = 0; WP_POLL_AT = 1000;
R.slow = [4999, 15999, 16000].map(n => wpPollTick(n, root(false))); R.slowPolls = POLLS;
""")
        R = run_js(src)
        self.assertEqual([R["strip"], R["none"], R["hidden"]], [4000, 15000, 15000])
        self.assertEqual(R["fast"], [False, True, True, False])   # 4 s after 1000 -> polls at 5000 and 9000
        self.assertEqual(R["fastPolls"], 2)
        self.assertEqual(R["slow"], [False, False, True])
        self.assertEqual(R["slowPolls"], 1)

    def test_strip_selector_ignores_empty_wrapper(self):
        src = (WP_BASE + "\n".join([jconst("WP_POLL_FAST"), js_fn("wpPollMs")]) + r"""
let Q = ''; R.ms = wpPollMs({querySelector: s => { Q = s; return null; }}); R.q = Q;
""")
        R = run_js(src)
        self.assertEqual(R["ms"], 15000)
        self.assertEqual(R["q"], '.wplw[data-sig]:not([data-sig=""])')

    def test_order_refetched_when_stale(self):
        src = (WP_BASE + "\n".join([jconst("WPPL_AT"), jconst("WPPL_STALE"), js_fn("wpOrderStale")]) + r"""
const N = %d;
R.missing = wpOrderStale('/p', N);
WPPL['/p'] = {a: ['x']}; WPPL_AT['/p'] = N - 5000; R.fresh = wpOrderStale('/p', N);
WPPL_AT['/p'] = N - 31000; R.stale = wpOrderStale('/p', N);
""" % NOW)
        R = run_js(src)
        self.assertEqual([R["missing"], R["fresh"], R["stale"]], [True, False, True])


if __name__ == "__main__":
    unittest.main()
