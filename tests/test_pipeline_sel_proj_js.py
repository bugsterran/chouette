"""«Pipelines» selection (web/js/48-pipeline.js plSelBind): PLS.sel is remembered per project, so a pipeline picked in
one project does not open as a borrowed read-only view in a project that has none; the legacy single key is ignored."""
import json
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e

ARCH = "{name: 'arch-map', from: '/u/a', ok: true}"


def run(body, store=None):
    src = ("const STORE = " + json.dumps(store or {}) + ";\n"
           "function lsJson(k, d){ try{ const v = JSON.parse(STORE[k] || 'null'); return v === null ? d : v; }catch(e){ return d; } }\n"
           "function lsSetJson(k, o){ STORE[k] = JSON.stringify(o); }\n"
           "const PLS = {proj: '', data: {}, std: ''};\n"
           + js_fn("plSelMap") + "\n" + js_fn("plSelBind") + "\nplSelBind(PLS);\n"
           + js_fn("plBorrows") + "\n" + js_fn("plBorrowOf") + "\n" + js_fn("plCur") + "\n"
           "PLS.data['/u/a'] = {ok: true, pipelines: [" + ARCH + ", {name: 'other', ok: true}], borrowed: []};\n"
           "PLS.data['/u/b'] = {ok: true, pipelines: [], suggest: [], borrowed: [" + ARCH + "]};\n"
           "const R = {};\n" + body + "\nR.store = STORE;\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PipelineSelPerProject(unittest.TestCase):
    def test_switch_to_empty_project_shows_its_own_view(self):
        r = run("PLS.proj = '/u/a'; PLS.sel = 'arch-map'; R.a = plCur().name;"
                " PLS.proj = '/u/b'; R.bsel = PLS.sel; R.b = plCur();"
                " PLS.proj = '/u/a'; R.back = PLS.sel; R.a2 = plCur().name;")
        self.assertEqual(r["a"], "arch-map")
        self.assertEqual(r["bsel"], "")
        self.assertIsNone(r["b"])   # no borrowed (read-only) row: the empty / «New pipeline» view
        self.assertEqual((r["back"], r["a2"]), ("arch-map", "arch-map"))

    def test_explicit_pick_still_opens_borrowed_view(self):
        r = run("PLS.proj = '/u/b'; PLS.sel = 'arch-map'; const p = plCur(); R.from = p && p.from;")
        self.assertEqual(r["from"], "/u/a")

    def test_persisted_and_reloaded(self):
        r = run("PLS.proj = '/u/a'; PLS.sel = 'other';")
        self.assertEqual(json.loads(r["store"]["chouette.plselp"]), {"/u/a": "other"})
        r2 = run("PLS.proj = '/u/a'; R.sel = PLS.sel; PLS.sel = ''; R.after = STORE['chouette.plselp'];", r["store"])
        self.assertEqual((r2["sel"], r2["after"]), ("other", "{}"))

    def test_legacy_and_bad_values_ignored(self):
        r = run("PLS.proj = '/u/b'; R.sel = PLS.sel; R.b = plCur();",
                {"chouette.plsel": "arch-map", "chouette.plselp": "not json"})
        self.assertEqual(r["sel"], "")
        self.assertIsNone(r["b"])
        r2 = run("PLS.proj = '/u/a'; R.sel = PLS.sel;", {"chouette.plselp": "[\"arch-map\"]"})
        self.assertEqual(r2["sel"], "")

    def test_unknown_remembered_name_falls_back_to_first(self):
        r = run("PLS.proj = '/u/a'; PLS.sel = 'gone'; R.a = plCur().name;")
        self.assertEqual(r["a"], "arch-map")


def run_pref(body, store=None):
    src = ("const STORE = " + json.dumps(store or {}) + ";\n"
           "function lsJson(k, d){ try{ const v = JSON.parse(STORE[k] || 'null'); return v === null ? d : v; }catch(e){ return d; } }\n"
           "function lsSetJson(k, o){ STORE[k] = JSON.stringify(o); }\n"
           "let SESS = []; const PLS = {proj: '/u/a', data: {}};\n" + js_fn("plProjPref") + "\n"
           "plProjPref(PLS, 'nowSid', 'chouette.plnowsid', '', v => typeof v === 'string');\n"
           "plProjPref(PLS, 'runSel', 'chouette.plrunsel', null, v => !!v && typeof v === 'object' && typeof v.sid === 'string' && typeof v.name === 'string' && v.rid != null);\n"
           "let LV = null; function plLiveRun(){ return LV; } function plRunNav(){ return null; }\n" + js_fn("plViewRun") + "\n"
           "const R = {};\n" + body + "\nR.store = STORE;\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PipelineRunPickSurvivesReload(unittest.TestCase):
    def test_now_sid_and_run_sel_persist_per_project(self):
        r = run_pref("PLS.nowSid = 's1'; PLS.runSel = {sid: 's1', name: 'chg', rid: 2, cur: 4}; PLS.proj = '/u/b'; R.b = [PLS.nowSid, PLS.runSel];")
        self.assertEqual(r["b"], ["", None])
        r2 = run_pref("R.a = [PLS.nowSid, PLS.runSel.rid]; PLS.nowSid = ''; R.after = STORE['chouette.plnowsid'];", r["store"])
        self.assertEqual((r2["a"], r2["after"]), (["s1", 2], "{}"))

    def test_bad_stored_values_ignored(self):
        r = run_pref("R.v = [PLS.nowSid, PLS.runSel];", {"chouette.plnowsid": "[1]", "chouette.plrunsel": json.dumps({"/u/a": {"sid": 1}})})
        self.assertEqual(r["v"], ["", None])

    def test_view_run_keeps_restored_pick_until_sessions_and_data_load(self):
        st = {"chouette.plrunsel": json.dumps({"/u/a": {"sid": "s1", "name": "chg", "rid": 2, "cur": 4}})}
        r = run_pref("plViewRun('/u/a', 'chg'); R.a = PLS.runSel && PLS.runSel.rid; SESS = [{sid: 's9'}]; plViewRun('/u/a', 'chg'); R.b = PLS.runSel && PLS.runSel.rid;"
                     " PLS.data['/u/a'] = {ok: true}; plViewRun('/u/a', 'chg'); R.c = PLS.runSel;", st)
        self.assertEqual((r["a"], r["b"], r["c"]), (2, 2, None))   # gone once both are in and the run no longer exists

    def test_project_switch_keeps_each_projects_pick(self):
        # plProjGo must not wipe the destination's saved nowSid/runSel; a nowSid whose session ended is dropped.
        go = "let PLNEW = null, PLDRAFT = null, PLSTD = false; function lsSet(){}\n" + js_fn("plProjGo") + "\n"
        st = {"chouette.plnowsid": json.dumps({"/u/b": "s2", "/u/c": "dead"}),
              "chouette.plrunsel": json.dumps({"/u/b": {"sid": "s2", "name": "chg", "rid": 2, "cur": 4}})}
        r = run_pref(go + "SESS = [{sid: 's1', state: 'tool'}, {sid: 's2', state: 'tool'}, {sid: 'dead', state: 'done'}];"
                     " PLS.nowSid = 's1'; plProjGo('/u/b'); R.b = [PLS.nowSid, PLS.runSel && PLS.runSel.rid];"
                     " plProjGo('/u/a'); R.a = PLS.nowSid; plProjGo('/u/c'); R.c = PLS.nowSid;", st)
        self.assertEqual((r["b"], r["a"], r["c"]), (["s2", 2], "s1", ""))

    def test_running_row_pick_drops_destination_past_run(self):
        pk = js_fn("plOvPick")
        self.assertLess(pk.index("plProjGo(proj)"), pk.index("PLS.runSel = null"))


if __name__ == "__main__":
    unittest.main()
