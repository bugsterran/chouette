"""Timeline age ticker (web/js/70-timeline-state.js tlAgeTick): a hidden tab neither writes #tlage nor polls;
the first visible tick reloads because tlAt went stale. setInterval/clock are stubbed (no real timers)."""
import json
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e

BASE = r"""
let cb = null; const setInterval = f => { cb = f; return 1; }; const clearInterval = () => {};
let NOW = 100000; const Date = {now: () => NOW};
const el = {textContent: ''};
var document = {hidden: true, getElementById: id => id === 'tlage' ? el : null};
const AGO = s => s + ' ago', U = (n, u) => n + u, T = s => s;
let tlAt = 0, tlOkAt = 0, tlAuto = 30, mainView = 'time', loads = 0, tlAgeTimer = 0;
"""
STUB_LOAD = "const loadTl = () => { loads++; tlAt = NOW; };\n"
# The shipped loadTl over a getJSON whose outcome the test sets (REP).
REAL_LOAD = ("let TLD = null, tlSeq = 0, tlBusy = false, tlErr = '', tlReqAt = 0, tlHours = 24, REP = null; const TL_TIMEOUT_S = 90;\n"
             "const paintTl = () => {}, tlWaitTick = () => {}, getJSON = () => REP();\n"
             + js_fn("fetchErrMsg") + "\n" + js_fn("loadTl") + "\n")


def run(body, load=STUB_LOAD):
    src = BASE + load + js_fn("tlAgeTick") + "\nconst R = {};\n(async () => {" + body + "\nprocess.stdout.write(JSON.stringify(R)); })().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlAgeHidden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = run(r"""
tlAgeTick();
for(let i = 0; i < 120; i++){ NOW += 1000; cb(); }
R.hidden = [loads, el.textContent];
document.hidden = false; NOW += 1000; cb();
R.visible = [loads, el.textContent !== ''];
""")

    def test_hidden_tab_does_not_poll_or_write(self):
        self.assertEqual(self.R["hidden"], [0, ""])

    def test_first_visible_tick_reloads(self):
        self.assertEqual(self.R["visible"], [1, True])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlFailedLoad(unittest.TestCase):
    def test_age_counts_from_the_last_stored_reply(self):
        r = run("""
REP = async () => ({ok: true}); await loadTl(true); document.hidden = false; tlAuto = 0; tlAgeTick();
NOW += 40000; cb(); R.before = el.textContent;
REP = async () => { throw new TypeError('Failed to fetch'); }; await loadTl(true); NOW += 5000; cb();
R.failed = el.textContent; R.kept = TLD; R.at = NOW - tlAt;
REP = async () => ({ok: true}); await loadTl(true); NOW += 2000; cb(); R.again = el.textContent;
""", REAL_LOAD)
        self.assertEqual(r, {"before": " · 40s ago (Manual)", "failed": " · 45s ago (Manual)", "kept": {"ok": True}, "at": 5000, "again": " · 2s ago (Manual)"})

    def test_browser_error_text_is_not_shown(self):
        r = run("""
const no = (n, m, x) => async () => { throw Object.assign(new Error(m), {name: n}, x); };
for(const [k, f] of [['net', no('TypeError', 'Failed to fetch')], ['http', no('Error', 'HTTP 503', {status: 503})], ['abort', no('AbortError', 'The user aborted a request.')]]){
  TLD = null; REP = f; await loadTl(true); R[k] = TLD.msg; }
REP = no('TypeError', 'Failed to fetch'); tlFetch('/w', 'a'); for(let i = 0; i < 6; i++) await 0; R.drawer = tlSelD['/wa'].msg;
""", REAL_LOAD + "const tlSelD = {}, tlSel = null, tlKey = (c, t) => c + t, workUrl = () => '', workGetJSON = () => REP();\n" + js_fn("tlFetch") + "\n")
        self.assertEqual(r, {"net": "Could not fetch — check the server", "http": "Could not fetch — HTTP 503", "abort": "Could not fetch — No response (90s)",
                             "drawer": "Could not fetch — check the server"})
