"""«Pipelines» jump before the project list loads (plOvPick + plLoadProjs): the picked project survives the list load."""
import json
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_pipeline_err_focus_js import _DOM
from tests.test_saver_quota_js import jconst

PRE = "\n".join([
    "const LS = {}; function lsSet(k, v){ LS[k] = v; } let SESS = [], PLVIEW = 'harness', PLAG = true, PLNEW = null, PLDRAFT = null, PLSTD = false, PAINTS = 0; function plPaint(){ PAINTS++; }",
    "let LIST = {ok: true, projects: [{path: '/own', n: 2}]}; async function getJSON(){ return LIST; }",
    "const PLS = {projs: null, proj: '/own', data: {}, busy: {}, sel: ''};",
])


def run(body):   # js_fn only finds plain `function`, so the async loader is cut out here
    js = PRE + "\n" + jconst("PL_PROJS_RETRY") + "\n" + js_fn("plProjGo") + "\n" + js_fn("plOvPick") + "\n" + js_fn("plOvSid") + "\n" + js_fn("plNowLive") + "\n" + js_fn("plLoadProjs") + "\n(async () => {" + body + "})();"
    r = subprocess.run(node_e(js), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode())
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PipelinePendingPick(unittest.TestCase):
    def test_jump_before_list_keeps_project(self):
        r = run("plOvPick('/borrow', 'bugfix'); await plLoadProjs();"
                "console.log(JSON.stringify([PLS.proj, PLS.sel, PLS.pend, PLVIEW, PLAG]));")
        self.assertEqual(r, ["/borrow", "bugfix", "", "pipe", False])

    def test_unlisted_remembered_project_still_resets(self):
        r = run("PLS.proj = '/gone'; await plLoadProjs(); console.log(JSON.stringify([PLS.proj]));")
        self.assertEqual(r, ["/own"])

    def test_pick_after_load_sets_no_pending(self):
        r = run("await plLoadProjs(); plOvPick('/borrow', 'x'); console.log(JSON.stringify([PLS.proj, PLS.pend || '']));")
        self.assertEqual(r, ["/borrow", ""])


# A failing list fetch under the real paint path: plLoadProjs -> plPaint -> paintPipe -> plLoadProjs.
RETRY = _DOM + """
const esc = s => s, T = s => s, fetchErrMsg = e => e && e.status ? 'HTTP ' + e.status : 'net', lsSet = () => {};
let NOW = 1e6, REQ = [], LOADS = [], POLLP = [], ERR = new Error('Failed to fetch'), LIST = null, DEF = '/def', mainView = 'pipe';
Date.now = () => NOW;
async function getJSON(u){ REQ.push([NOW, u]); if(REQ.length > 40) throw new Error('loop'); if(ERR) throw ERR; return LIST; }
function plLoad(p){ if(!PLS.data[p]) LOADS.push(p); } function strDefProj(){ return DEF; }
document.getElementById = () => box;
const wait = () => new Promise(r => setImmediate(r));
PLS = { off: false, proj: '/mine', projs: null, data: {}, busy: {}, pend: '' };
"""


def retry(body):
    js = RETRY + jconst("PL_PROJS_RETRY") + "\n" + "\n".join(js_fn(f) for f in ("plFocusKey", "paintPipe", "plPaint", "plFeatReset", "plLoadProjs"))
    js += "\nconst _p = plPaint; plPaint = function(a){ POLLP.push(a === true); return _p.apply(null, arguments); };"
    r = subprocess.run(node_e(js + "\n(async () => {" + body + "})();"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode())
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ProjectListRetry(unittest.TestCase):
    def test_failing_list_asks_once_per_5s_and_never_loops(self):
        r = retry("for(let i = 0; i < 24; i++){ paintPipe(box, true); await wait(); await wait(); NOW += 500; }"
                  "console.log(JSON.stringify([REQ.map(x => x[0] - 1e6), PLS.projs]));")
        self.assertEqual(r, [[0, 5000, 10000], {"ok": False, "msg": "net"}])

    def test_list_comes_back_with_the_chosen_project(self):
        r = retry("PLS.pend = '/mine'; paintPipe(box, true); await wait(); PLS.data['/mine'] = { ok: false, msg: 'net' };"
                  "const a = [PLS.proj, PLS.pend]; BODY = 'b'; NOW += 5000; ERR = null; LIST = { ok: true, projects: [{ path: '/own', n: 2 }, { path: '/mine', n: 0 }] };"
                  "LOADS = []; POLLP = []; paintPipe(box, true); await wait(); await wait(); NOW += 60000; paintPipe(box, true); await wait();"
                  "console.log(JSON.stringify([a, PLS.proj, PLS.pend, PLS.projs.ok, LOADS[0], POLLP, REQ.length]));")
        # the project that failed with the list is asked for again; the repaint of a retry is a poll repaint (caret, open select)
        self.assertEqual(r, [["/mine", "/mine"], "/mine", "", True, "/mine", [True], 2])

    def test_failed_list_picks_no_project(self):
        r = retry("PLS.proj = ''; paintPipe(box, true); await wait(); paintPipe(box, true); const a = PLS.proj;"
                  "NOW += 5000; ERR = null; LIST = { ok: true, projects: [] }; paintPipe(box, true); await wait(); await wait();"
                  "console.log(JSON.stringify([a, PLS.proj]));")
        self.assertEqual(r, ["", "/def"])

    def test_404_is_off_and_never_retries(self):
        r = retry("ERR = Object.assign(new Error('x'), { status: 404 }); for(let i = 0; i < 5; i++){ paintPipe(box, true); await wait(); NOW += 9000; }"
                  "const n = REQ.length; plFeatReset(); ERR = null; LIST = { ok: true, projects: [] }; paintPipe(box, true); await wait();"
                  "console.log(JSON.stringify([n, REQ.length, PLS.off]));")
        self.assertEqual(r, [1, 2, False])

    def test_pick_during_the_outage_survives_the_list(self):
        r = run("LIST = null; await plLoadProjs(); plProjGo('/borrow'); LIST = {ok: true, projects: [{path: '/own', n: 2}]}; PLS.projsAt = 0;"
                "await plLoadProjs(); console.log(JSON.stringify([PLS.proj, PLS.pend]));")
        self.assertEqual(r, ["/borrow", ""])


if __name__ == "__main__":
    unittest.main()
