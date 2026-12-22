"""Security badge/window (web/js/84l-structure-arch-checks.js): a scan where no scanner ran ok reads «not checked», never «issues 0»;
window header counts are scanner totals (image scans included), matching the badge's archChkSum."""
import json
import re
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_struct_arch_checks_js import run

NONE_RAN = {"at": 1700000000, "tools": [{"id": "semgrep", "status": "fail", "why": "exit 2", "n": {}}, {"id": "osv", "status": "missing", "n": {}}], "top": []}
CLEAN = {"at": 1700000000, "tools": [{"id": "semgrep", "status": "ok", "n": {}}], "top": []}
NEVER = {"tools": [], "top": []}
IMG = {"at": 1700000000, "tools": [{"id": "bandit", "status": "ok", "n": {"high": 1}},
                                   {"id": "trivy-image", "target": "node:18", "status": "ok", "n": {"critical": 1, "high": 2}}],
       "top": [{"tool": "bandit", "file": "a.py", "line": 1, "rule": "B1", "sev": "high"}]}


_OPEN = [{"sev": "critical", "file": "a.env", "line": 1, "key": "gitleaks:aws-token", "ai": False, "at": 1, "commit": "a" * 40},
         {"sev": "critical", "file": "b.env", "line": 2, "key": "gitleaks:pem-key", "ai": False, "at": 1, "commit": "a" * 40}]
_AI = {"sev": "high", "file": "x.py", "line": 3, "key": "missing-authz", "ai": True, "at": 1, "commit": "a" * 40}


def _prev(status, open_=_OPEN, **kw):
    """Scan where semgrep ran clean and gitleaks has `status` (None = no row), with `open_` still open in the log."""
    tools = [{"id": "semgrep", "status": "ok", "n": {}}] + ([{"id": "gitleaks", "status": status, "n": {}}] if status else [])
    return dict({"at": 1700000000, "tools": tools, "top": [], "log": {"at_scan": 1, "open": open_, "resolved": [], "fp": []}}, **kw)


def _d(sec):
    return {"checks": {"security": sec}}


class Unchecked(unittest.TestCase):
    def test_badge_states(self):
        r = run("globalThis.lsJson = () => ({}); const qs = " + json.dumps([_d(NONE_RAN), _d(CLEAN), _d(NEVER)]) + ";"
                "console.log(JSON.stringify(qs.map(x => archChkTopBtn(x, '/r'))));", lang="en")
        self.assertIn(">Security not checked</button>", r[0])
        self.assertIn("strbg-archckin", r[0])
        self.assertNotIn("archckiw", r[0])
        self.assertIn(">Security issues 0</button>", r[1])       # ran clean stays amber «issues 0»
        self.assertIn("strbg-archckiw", r[1])
        self.assertIn(">Security not checked</button>", r[2])   # never scanned is unknown too, not «issues 0»
        self.assertIn("strbg-archckin", r[2])

    def test_window_never_scanned_head(self):
        # never scanned: headline and title read «Never checked», no zero counts, no «Top issues 0»
        r = run("globalThis.lsJson = () => ({}); const qs = " + json.dumps([_d(NEVER), _d(CLEAN)]) + ";"
                "console.log(JSON.stringify([archChkWinHtml('/r', qs[0], {sel: {}}, []), archChkHead(qs[0], 0),"
                " archChkHead(qs[1], 0)]));", lang="en")
        self.assertIn("<b>Never checked</b>", r[0])
        self.assertNotIn("Top issues", r[0])
        self.assertNotIn("Critical 0", r[0])
        self.assertEqual(r[1:], ["Never checked", "Top issues 0"])

    def test_window_none_ran_line(self):
        r = run("globalThis.lsJson = () => ({}); const qs = " + json.dumps([_d(NONE_RAN), _d(CLEAN)]) + ";"
                "console.log(JSON.stringify(qs.map(x => archChkWinHtml('/r', x, {sel: {}}, []))));", lang="en")
        self.assertIn(">No scanner ran</div>", r[0])
        self.assertIn(">No scanner findings</div>", r[1])

    def test_window_never_status_not_clean(self):
        # never scanned is unknown: the status line must not read clean
        r = run("globalThis.lsJson = () => ({}); const x = " + json.dumps(_d(NEVER)) + ";"
                "console.log(JSON.stringify([archChkWinHtml('/r', x, {sel: {}}, [])]));", lang="en")
        self.assertIn(">No scanner ran</div>", r[0])
        self.assertNotIn("No scanner findings", r[0])

    def test_window_none_ran_head(self):
        # scanned but no scanner ok: «Security not checked» headline, no «Top issues» and no zero counts
        r = run("globalThis.lsJson = () => ({}); const x = " + json.dumps(_d(NONE_RAN)) + ";"
                "console.log(JSON.stringify([archChkWinHtml('/r', x, {sel: {}}, []), archChkHead(x, 0)]));", lang="en")
        self.assertIn("<b>Security not checked</b>", r[0])
        self.assertNotIn("Top issues", r[0])
        self.assertNotIn("critical 0", r[0].lower())
        self.assertIn("ckwlast", r[0])   # scan time still shown
        self.assertEqual(r[1], "Security not checked")

    def _r(self, secs, body, pre=""):
        return run("globalThis.lsJson = () => ({}); " + pre + "const qs = " + json.dumps([_d(s) for s in secs]) + ";"
                   "console.log(JSON.stringify(" + body + "));", lang="en")

    def test_failed_scanner_keeps_its_old_findings(self):   # S1: «Security issues 0» while 2 critical secrets were open
        st = ["fail", "timeout", "skipped", "missing", None, "ok"]
        r = self._r([_prev(x) for x in st], "qs.map(x => archChkPrev(x, '/r'))")
        self.assertEqual(r, [{"n": 2, "lv": "critical", "tools": [{"id": "gitleaks", "st": s}]} for s in
                             ("failed", "timeout", "skipped", "missing", "missing")] + [None])
        bad = _prev("fail")
        ran = dict(bad, tools=[dict(t, status="fail") for t in bad["tools"]])   # no scanner ran at all
        b, w, h, n = self._r([bad, ran], "[archChkTopBtn(qs[0], '/r'), archChkWinHtml('/r', qs[0], {sel: {}}, []), archChkHead(qs[0], 0), archChkTopBtn(qs[1], '/r')]")
        self.assertIn(">Security · 2 open from an earlier scan</button>", b)
        for x in (b, n):                                       # red: neither amber nor the grey «not checked»
            self.assertNotIn("archckiw", x)
            self.assertNotIn("archckin", x)
        self.assertIn(">Security not checked · 2 open from an earlier scan</button>", n)
        self.assertEqual(h, "Security")
        self.assertIn("color:var(--nx-err,#f45460)\">2 open from an earlier scan · gitleaks failed</span>", w)
        self.assertNotIn("Top issues 0", w)
        self.assertNotIn("No scanner findings", w)
        self.assertIn("critical 0 · high 0", w)                # this scan's own count, never summed

    def test_earlier_findings_edges(self):
        low = [dict(_OPEN[0], sev="low")]
        two = _prev("fail", _OPEN, tools=[{"id": "gitleaks", "status": "ok", "n": {}}, {"id": "gitleaks", "status": "fail", "n": {}}],
                    top=[{"tool": "gitleaks", "file": "a.env", "line": 1, "rule": "aws-token", "sev": "high"}])
        cap = _prev("fail", _OPEN * 100)
        cut = _prev("fail", _OPEN, log={"open": _OPEN, "n": {"open": 9}})
        secs = [_prev("fail", [_AI]), _prev("fail", []), dict(_prev("fail"), log=None), _prev("fail", low), two, cap, cut,
                _prev("fail", [dict(_OPEN[0], key="gitleaks:<b>")], tools=[{"id": "<b>", "status": "ok", "n": {}}])]
        ai, none, nolog, amber, folder, c200, n9, _x = self._r(secs, "qs.map(x => archChkPrev(x, '/r'))")
        self.assertEqual((ai, none, nolog), (None, None, None))   # AI rows are not scanner findings; no log = unknown
        self.assertEqual((amber["lv"], folder["n"], folder["tools"]), ("low", 1, [{"id": "gitleaks", "st": "failed"}]))   # one folder failed
        self.assertEqual((c200["ge"], n9["ge"]), (True, True))
        b, t = self._r(secs, "[archChkTopBtn(qs[3], '/r'), archChkTopBtn(qs[5], '/r')]")
        self.assertIn("strbg-archckiw", b)
        self.assertIn("≥200 open from an earlier scan", t)
        hid = self._r([_prev("fail")], "[archChkPrev(qs[0], '/r').n, archChkPrev(qs[0]).n, archChkPrev(qs[0], '/z').n]",
                      "globalThis.lsJson = () => ({'/r': ['gitleaks:pem-key']}); ARCH.cache = {};").copy()
        self.assertEqual(hid, [1, 2, 2])                       # hidden rules leave it as they leave the badge

    def test_prev_works_when_extracted_alone(self):   # C4: 49b loads it without the rest of this file
        r = subprocess.run(node_e(js_fn("archChkPrev") + "\nconsole.log(JSON.stringify([archChkPrev(%s), archChkPrev(null), archChkPrev({})]));"
                                  % json.dumps(_d(_prev("fail")))), stdout=subprocess.PIPE, check=True, timeout=20)
        self.assertEqual(json.loads(r.stdout), [{"n": 2, "lv": "critical", "tools": [{"id": "gitleaks", "st": "failed"}]}, None, None])

    def test_open_ai_review_is_named_beside_the_count(self):   # S2: never added, never a plain «0»
        b, w, z = self._r([_prev("ok", [_AI]), _prev("ok", [])], "[archChkTopBtn(qs[0], '/r'), archChkWinHtml('/r', qs[0], {sel: {}}, []), archChkTopBtn(qs[1], '/r')]")
        self.assertIn(">Security issues 0 · AI review 1 open (unverified)</button>", b)
        self.assertIn("<span class=ckwai>AI review 1 open (unverified)</span>", w)
        self.assertIn(">Security issues 0</button>", z)

    def test_two_versions_are_two_rows_and_two_ticks(self):   # S6
        x = {"tool": "osv-scanner", "file": "package-lock.json", "line": 1, "rule": "GHSA-aaaa-bbbb-cccc", "sev": "high", "pkg": "lodash"}
        s = {"at": 1, "tools": [{"id": "osv-scanner", "status": "ok", "n": {"high": 2}}], "top": [dict(x, ver="4.17.0"), dict(x, ver="3.0.1")]}
        keys, one, win, fix = self._r([s], "(() => { const t = archChkTop(qs[0]), sel = {[archChkSelKey(t[0])]: 1};"
                                      " return [t.map(archChkSelKey), archChkSel(qs[0], sel, {}, []).map(y => y.ver),"
                                      " archChkWinHtml('/r', qs[0], {sel}, []), archChkFixKeys(t)]; })()")
        self.assertEqual(len(set(keys)), 2)
        self.assertEqual(one, ["4.17.0"])
        self.assertEqual((win.count("data-ckk="), win.count("data-ckk=") - len(re.findall(r'data-ckk="[^"]*" checked', win))), (2, 1))
        self.assertIn("lodash 3.0.1", win)
        self.assertEqual(fix, ["osv-scanner\tpackage-lock.json\t1\tGHSA-aaaa-bbbb-cccc"])   # stored keys keep four fields, no repeat

    def test_ko_labels(self):
        r = run("globalThis.lsJson = () => ({}); const x = " + json.dumps(_d(NONE_RAN)) + ";"
                "console.log(JSON.stringify([archChkTopBtn(x, '/r'), archChkWinHtml('/r', x, {sel: {}}, [])]));")
        self.assertIn(">보안 미점검</button>", r[0])
        self.assertIn(">실행된 검사기 없음</div>", r[1])

    def test_header_counts_include_image(self):
        r = run("globalThis.lsJson = () => ({}); const x = " + json.dumps(_d(IMG)) + ";"
                "console.log(JSON.stringify([archChkWinHtml('/r', x, {sel: {}}, []), archChkWinHtml('/r', x, {sel: {}, sev: 'critical'}, []),"
                " archChkWinHtml('/r', x, {sel: {}, tool: 'bandit'}, [])]));", lang="en")
        self.assertIn("critical 1 · high 3 · medium 0 · low 0", r[0])
        self.assertIn("<span>critical 1 · shown 0 of 1</span>", r[1])
        self.assertIn("critical 0 · high 1 · medium 0 · low 0", r[2])


if __name__ == "__main__":
    unittest.main()
