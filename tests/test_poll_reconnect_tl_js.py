"""Reconnect refreshes a stale Timeline error note (web/js/95-poll.js pollReconnTl): tlErr is set only by a failed loadTl,
and the next unforced loadTl waits for tlAuto (never under «Manual»), so the reconnect branch forces one fetch."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import js_all, js_fn
from tests._node import node_e

BASE = r"""
let tlErr = '', mainView = 'time', CALLS = [];
var document = {hidden: false};
function loadTl(force){ CALLS.push(force === true); }
function softErr(){}
"""


def run(body):
    js = (BASE + js_fn("pollReconnTl") + "\nconst R = {};\n" + body
          + "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PollReconnectTl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = run(r"""
tlErr = 'Could not fetch — showing the last data received'; pollReconnTl(); R.err = CALLS.slice();
CALLS = []; tlErr = ''; pollReconnTl(); R.clear = CALLS.slice();
CALLS = []; tlErr = 'x'; mainView = 'chat'; pollReconnTl(); R.other = CALLS.slice();
CALLS = []; mainView = 'time'; document.hidden = true; pollReconnTl(); R.hidden = CALLS.slice();
""")

    def test_error_note_forces_one_fetch(self):
        self.assertEqual(self.R["err"], [True])

    def test_no_fetch_without_error(self):
        self.assertEqual(self.R["clear"], [])

    def test_no_fetch_off_timeline_or_hidden(self):
        self.assertEqual(self.R["other"], [])
        self.assertEqual(self.R["hidden"], [])

    def test_reconnect_branch_calls_it(self):
        poll = re.search(r"^async function poll\(.*?^}$", js_all(), re.M | re.S).group(0)
        self.assertRegex(poll, r"if\(wasDown\)\{[^}]*pollReconnTl\(\)")
        self.assertRegex(poll, r"if\(wasDown\)\{[^}]*pollReconnView\(\); \}[^\n]*\n\s*else if\(reconnVw\) pollReconnView\(\);")


VIEWS = r"""
let mainView = '', CALLS = [], BR = null, HIST = null, RETRO = null, strErr = '', strOn = ['/r'], reconnVw = false;
const ARCH = {cache: {}, fail: {}};
var document = {hidden: false};
function loadBr(f){ CALLS.push(['br', f]); } function loadHist(f){ CALLS.push(['hist', f]); } function loadRetro(f){ CALLS.push(['retro', f]); }
function loadStruct(f){ CALLS.push(['struct', f]); } function archFetch(p, f){ CALLS.push(['arch', p, f]); }
function softErr(k, e){ throw e; }
const go = v => { mainView = v; CALLS = []; pollReconnView(); return CALLS; };
const bad = () => { BR = {ok: false, msg: 'x'}; HIST = {ok: false}; RETRO = {ok: false}; strErr = 'x'; ARCH.fail = {'/r': 1}; };
"""
TABS = ("br", "hist", "retro", "struct")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PollReconnectViews(unittest.TestCase):
    def _run(self, body):
        js = VIEWS + js_fn("pollReconnView") + "\nconst V = " + json.dumps(TABS) + ", R = {};\n" + body + "\nprocess.stdout.write(JSON.stringify(R));"
        r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout)

    def test_each_view_in_error_loads_once(self):
        r = self._run("bad(); V.forEach(v => { R[v] = go(v); }); R.ov = go('ov'); strErr = ''; R.arch = go('struct');")
        self.assertEqual(r, {"br": [["br", True]], "hist": [["hist", True]], "retro": [["retro", True]],
                             "struct": [["struct", True], ["arch", "/r", True]], "ov": [], "arch": [["arch", "/r", True]]})

    def test_no_call_when_ok_loading_empty_or_off(self):
        r = self._run("R.none = V.map(go); BR = {ok: true}; HIST = {ok: true}; RETRO = {ok: true}; ARCH.fail = {'/other': 1}; R.ok = V.map(go);"
                      " BR = {ok: false, empty: true}; RETRO = {ok: false, off: true}; R.off = V.map(go);")
        self.assertEqual(r, {"none": [[]] * 4, "ok": [[]] * 4, "off": [[]] * 4})

    def test_hidden_tab_retries_once_visible(self):
        r = self._run("bad(); document.hidden = true; R.hid = [go('br'), reconnVw]; document.hidden = false; R.vis = [go('br'), reconnVw];")
        self.assertEqual(r, {"hid": [[], True], "vis": [[["br", True]], False]})


if __name__ == "__main__":
    unittest.main()
