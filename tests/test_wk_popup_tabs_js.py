"""Work-log routing (35c wkPopup/wkHostOf): an open work popup takes the item as a tab; closed -> new window;
Shift -> own window; a moment (&at=) item and its window stay separate; a failing cross-window call falls back to a window."""
import json
import os
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e


def run(body):
    src = ("let POPS = {}, WKHOST = '', WKSHIFT = 0; const WKAT = {}; const R = {opened: [], reopen: [], err: []};\n"
           "function softErr(k){ R.err.push(k); }\n"
           "function fakeWin(name, tabs, bad){ return {name, closed: false, focus(){},\n"
           "  wkReopen(c, t){ if(bad) throw new Error('x'); R.reopen.push(name + ':' + t); tabs.push(t); },\n"
           "  wkHasTab(c, t){ return tabs.includes(t); }}; }\n"
           "function popOpen(url, name){ if(POPS[name]) return POPS[name]; R.opened.push(name);"
           " return POPS[name] = fakeWin(name, [], false); }\n"
           + "\n".join(js_fn(f) for f in ("popName", "wkHostOf", "wkPopup"))
           + "\n" + body + "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WkPopupTabs(unittest.TestCase):
    def test_closed_opens_window_then_open_adds_tab(self):
        R = run("wkPopup('/p', 'sess:/p'); wkPopup('/p', 'agA');")
        self.assertEqual(R["opened"], ["chouette_work_sess__p"])
        self.assertEqual(R["reopen"], ["chouette_work_sess__p:agA"])

    def test_closed_popup_opens_new_window(self):
        R = run("wkPopup('/p', 'sess:/p'); POPS['chouette_work_sess__p'].closed = true; wkPopup('/p', 'agA');")
        self.assertEqual(R["opened"], ["chouette_work_sess__p", "chouette_work_agA"])
        self.assertEqual(R["reopen"], [])

    def test_shift_opens_separate_window(self):
        R = run("wkPopup('/p', 'sess:/p'); WKSHIFT = Date.now(); wkPopup('/p', 'agA');")
        self.assertEqual(R["opened"], ["chouette_work_sess__p", "chouette_work_agA"])

    def test_existing_tab_wins_over_last_host(self):
        R = run("wkPopup('/p', 'a1'); wkPopup('/p', 'a2'); WKSHIFT = Date.now(); wkPopup('/p', 'b1'); WKSHIFT = 0;"
                "wkPopup('/p', 'a2');")
        self.assertEqual(R["opened"], ["chouette_work_a1", "chouette_work_b1"])
        self.assertEqual(R["reopen"], ["chouette_work_a1:a2", "chouette_work_a1:a2"])

    def test_moment_is_own_window_and_never_host(self):
        R = run("wkPopup('/p', 'sess:/p|s', 100); wkPopup('/p', 'agA');")
        self.assertEqual(R["opened"], ["chouette_work_sess__p_s_100", "chouette_work_agA"])
        self.assertEqual(R["reopen"], [])

    def test_failing_cross_window_call_falls_back(self):
        R = run("POPS.chouette_work_x = fakeWin('chouette_work_x', [], true); wkPopup('/p', 'agA');")
        self.assertEqual(R["opened"], ["chouette_work_agA"])
        self.assertEqual(R["err"], ["wkReopen"])

    def test_non_ascii_or_cut_names_stay_apart(self):
        # Every non-ASCII letter becomes «_»: two folders of equal length shared one window, so the second never opened.
        R = run("const n = s => popName('p_', s), L = 'a'.repeat(130);"
                " R.x = [n('/w/가나'), n('/w/다라'), n('/w/가나'), n('x' + L), n('y' + L), n('/w/a-b')];")
        a, b, a2, x, y, plain = R["x"]
        self.assertNotEqual(a, b)
        self.assertEqual(a, a2)                       # the same item finds its own window again
        self.assertNotEqual(x, y)
        self.assertEqual(plain, "p__w_a_b")           # short ASCII names carry no hash
        for s in R["x"]:
            self.assertRegex(s, r"^[A-Za-z0-9_]+$")

    def test_diff_of_a_second_korean_folder_opens_its_own_window(self):
        R = run("const ISPOP = false;\n" + js_fn("loadDiff") + "\nloadDiff('/w/가나'); loadDiff('/w/다라'); loadDiff('/w/가나');")
        self.assertEqual(len(R["opened"]), 2)
        self.assertEqual(len(set(R["opened"])), 2)


if __name__ == "__main__":
    unittest.main()
