"""«Overview» verdict line per session card (49h ovVdLine, 63d) and the gate word after PASS in «Recently finished» (49b ovRunRow):
exact texts in both languages, tones, the PASS rule, foreign gate rows, the poll. Node harness of tests/test_overview_js.py with the
real dictionaries; the clock and the network are stubbed."""
import html
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_switch
from tests._load import ROOT
from tests._node import node_e
from tests.test_overview_changes_js import h as chg_h
from tests.test_overview_js import FAKE_DOM, H, SECRET, body, js, sess
from tests.test_pl_now_js import PRE

SRC = {}
for _n in ("js/49h-overview-verdict.js", "css/63d-overview-verdict.css"):
    with open(os.path.join(ROOT, "web", *_n.split("/")), encoding="utf-8") as _f:
        SRC[_n] = _f.read()
_STUBS = [ln for ln in PRE.splitlines() if ln.startswith(("const T = ", "const TV = "))]
assert len(_STUBS) == 2
PRE_I = PRE.replace("\n".join(_STUBS), "var LANG = 'en';\n" + i18n_switch(("T", "TV")))   # the real texts instead of the echo stubs
assert PRE_I != PRE
NOW_S = 1000   # Date.now of the harness, in seconds
DONE = {"o": "done", "t0": 0, "t1": 0}
DEFS = "VISIT_DEFS['/w/p01'] = {at: 1, map: {chg: ['Design', 'Ship']}};"
TONE = {"is-ok": "ok", "is-warn": "warn", "is-fail": "err", "is-idle": "mut"}


def nrun(code):
    r = subprocess.run(node_e(PRE_I + H + SRC["js/49h-overview-verdict.js"] + "\n" + code), capture_output=True, text=True, timeout=30, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(r.stdout)


def vd(st, n=None, nf=None, at=900, after=0):
    return {"st": st, "n": n, "nf": nf, "at": at, "after": after}


def load(rows, runs=None, ready=True):
    return "OVVD.d = " + js({"ready": ready, "rows": rows, "runs": runs or {}}) + "; OVVD.ok = Date.now();"


def lines(cases):
    """[(session row, verdict row or None, runs)] -> [{lang: (tone, text, tooltip)} or '' per language]."""
    code = DEFS + "const out = [];"
    for x, v, runs in cases:
        code += load({x["sid"]: v} if v else {}, runs) + "{ const x = " + js(x) + ", o = []; for(const l of ['en', 'ko']){ LANG = l; o.push(ovVdLine(x)); } out.push(o); }"
    return [{lg: parts(h) for lg, h in zip(("en", "ko"), pair)} for pair in nrun(code + "console.log(JSON.stringify(out));")]


def parts(h):
    if not h:
        return ""
    m = re.fullmatch(r'<span class="ovvd stat-w (is-\w+)" title="([^"]*)"><i class=ovvdt aria-hidden=true></i><span class=ovvdx>([^<]*)</span></span>', re.sub(r"<span class=ovvdn>([^<]*)</span>", r"\1", h))   # ovvdn = the result part
    assert m, h
    return TONE[m.group(1)], m.group(3), m.group(2)


BTN = re.compile(r'<button type=button class=ovvdc data-ovchg data-ovcwd="([^"]*)" data-ovsid="([^"]*)" title="([^"]*)">([^<]*)</button>(?=</span>$)')


def chg(v, x=None):
    """The test-change button of one verdict row -> {lang: (button text, tooltip lines) or None}, plus the line without it."""
    x, out = x or sess(1), {}
    code = load({x["sid"]: v}) + "const x = " + js(x) + "; console.log(JSON.stringify(['en', 'ko'].map(l => { LANG = l; return ovVdLine(x); })));"
    for lg, h in zip(("en", "ko"), nrun(code)):
        m = BTN.search(h)
        out[lg] = (m.group(4), html.unescape(m.group(3)).split("\n")) if m else None
        out[lg + "_line"] = parts(BTN.sub("", h))
    return out


def ran(end=900, rid=500, **kw):
    r = {"name": "chg", "cur": "Ship", "t0": rid, "rid": rid, "end": end, "stages": {"Design": DONE, "Ship": DONE}}
    r.update(kw)
    return r


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewVerdict(unittest.TestCase):
    # R1 ──────────────────────────────────────────────────────────────────────
    def test_texts_en_ko(self):
        want = [
            (vd("pass", 214, after=2), "warn", "214 tests passed · 2 files edited after", "테스트 214 통과 · 그 뒤 수정 2파일"),
            (vd("pass", 214, after=1), "warn", "214 tests passed · 1 file edited after", "테스트 214 통과 · 그 뒤 수정 1파일"),
            (vd("pass", 214), "ok", "214 tests passed · no edits recorded after", "테스트 214 통과 · 그 뒤 수정 기록 없음"),
            (vd("pass", 1), "ok", "1 test passed · no edits recorded after", "테스트 1 통과 · 그 뒤 수정 기록 없음"),
            (vd("pass"), "ok", "Tests passed, count not known · no edits recorded after", "테스트 통과, 개수 모름 · 그 뒤 수정 기록 없음"),
            (vd("pass", 5, after=None), "mut", "5 tests passed · later edits unknown", "테스트 5 통과 · 그 뒤 수정은 모름"),   # not known: no zero, never the ok tone
            (vd("gate", after=None), "mut", "Gate passed · later edits unknown", "게이트 통과 · 그 뒤 수정은 모름"),
            (vd("fail", 5, 2, after=None), "err", "2 of 5 tests failed · later edits unknown", "테스트 실패 2 / 5 · 그 뒤 수정은 모름"),
            (vd("gfail", after=None), "err", "Gate failed · later edits unknown", "게이트 실패 · 그 뒤 수정은 모름"),
            (vd("unk", after=None), "mut", "Test result unknown · later edits unknown", "테스트 결과 모름 · 그 뒤 수정은 모름"),
            (vd("fail", 55, 3, after=1), "err", "3 of 55 tests failed · 1 file edited after", "테스트 실패 3 / 55 · 그 뒤 수정 1파일"),
            (vd("fail", None, 11), "err", "11 tests failed · no edits recorded after", "테스트 실패 11 · 그 뒤 수정 기록 없음"),
            (vd("fail", None, 1), "err", "1 test failed · no edits recorded after", "테스트 실패 1 · 그 뒤 수정 기록 없음"),
            (vd("fail", 55), "err", "Tests failed · no edits recorded after", "테스트 실패 · 그 뒤 수정 기록 없음"),   # count not known: never «0 failed»
            (vd("unk", after=3), "mut", "Test result unknown · 3 files edited after", "테스트 결과 모름 · 그 뒤 수정 3파일"),
            (vd("none", at=None, after=None), "mut", "No test record", "테스트 기록 없음"),
            (vd("gate"), "ok", "Gate passed · no edits recorded after", "게이트 통과 · 그 뒤 수정 기록 없음"),
            (vd("gate", after=4), "warn", "Gate passed · 4 files edited after", "게이트 통과 · 그 뒤 수정 4파일"),
            (vd("gfail", after=1), "err", "Gate failed · 1 file edited after", "게이트 실패 · 그 뒤 수정 1파일"),
        ]
        got = lines([(sess(1), w[0], None) for w in want])
        for (v, tone, en, ko), g in zip(want, got):
            self.assertEqual((g["en"][:2], g["ko"][:2]), ((tone, en), (tone, ko)), v)
        tip = got[0]["en"][2].split("\n")
        self.assertEqual(tip[0], "214 tests passed · 2 files edited after")
        self.assertRegex(tip[1], r"^Run ended \d\d-\d\d \d\d:\d\d$")
        self.assertEqual(tip[2], "Counts code files this session changed with its edit tools or named in a Bash command; files changed by a script it ran are not seen")
        self.assertEqual(got[0]["ko"][2].split("\n")[2], "이 세션이 편집 도구로 바꾸거나 Bash 명령에 적은 코드 파일을 셉니다. 실행한 스크립트가 바꾼 파일은 알 수 없습니다")
        self.assertRegex(got[14]["en"][2], r"\nRun started \d\d-\d\d ")                       # unknown: `at` is the start of the step
        self.assertEqual(got[15]["en"][2], "No test record")                                  # none: no time, nothing counted

    # Test changes between a failed run and the pass after it ──────────────────
    def test_change_texts_en_ko(self):
        open_ = ("Open this session's changed files", "이 세션의 변경 파일 열기")
        fewer = ("The pass ran fewer tests than the failed run; it may be a narrower run", "통과한 실행이 실패한 실행보다 테스트를 적게 돌렸습니다. 범위를 좁힌 실행일 수 있습니다")
        unsure = ("Some changes in that time could not be matched to this session", "그 사이 변경 중 일부는 이 세션의 것인지 확인할 수 없습니다")
        for n, f, more, a, en, ko, notes in (
                (214, 1, False, None, "1 test file changed after the failure", "실패 뒤 테스트 파일 1개 변경", ()),
                (214, 3, False, None, "3 test files changed after the failure", "실패 뒤 테스트 파일 3개 변경", ()),
                (214, 1, True, None, "1 or more test files changed after the failure", "실패 뒤 테스트 파일 1개 이상 변경", (unsure,)),
                (16, None, False, 957, "957 → 16 tests", "테스트 957 → 16개", (fewer,)),
                (1, None, False, 5, "5 → 1 test", "테스트 5 → 1개", (fewer,)),
                (214, 1, False, 231, "231 → 214 tests · 1 test file changed after the failure", "테스트 231 → 214개 · 실패 뒤 테스트 파일 1개 변경", (fewer,)),
                (214, 2, True, 231, "231 → 214 tests · 2 or more test files changed after the failure", "테스트 231 → 214개 · 실패 뒤 테스트 파일 2개 이상 변경", (fewer, unsure))):
            for after in (0, 2, None):                                                        # tone and words of the line stay what they are without it
                v = vd("pass", n, after=after)
                got, bare = chg(dict(v, tfiles=f, tmore=more, tfrom=a)), chg(v)
                self.assertEqual([got["en_line"], got["ko_line"]], [bare["en_line"], bare["ko_line"]])
                for i, (lg, txt) in enumerate((("en", en), ("ko", ko))):
                    self.assertEqual(got[lg], (txt, [txt] + [q[i] for q in notes] + [open_[i]]))

    def test_change_unknown_draws_nothing(self):
        for v in ({}, {"tfiles": None, "tmore": False, "tfrom": None}, {"tfiles": 0}, {"tfiles": None, "tmore": True}, {"tfiles": "2"}, {"tfrom": 214}, {"tfrom": 200}, {"tfrom": 0}):
            self.assertIsNone(chg(dict(vd("pass", 214), **v))["en"], v)
        for n in (None, 0):                                                                   # a count is missing: no pair
            self.assertIsNone(chg(dict(vd("pass", n), tfrom=9))["en"], n)
        for st in ("fail", "gfail", "gate", "unk", "none"):                                   # only beside a test pass
            self.assertIsNone(chg(dict(vd(st, 5), tfiles=2, tfrom=9))["en"], st)

    def test_change_button_opens_layer(self):
        evil = '/w/"><img src=x onerror=1>'
        h = nrun(load({"s01": dict(vd("pass", 214), tfiles=1, tfrom=231)}) + "console.log(JSON.stringify(ovVdLine(" + js(sess(1, cwd=evil)) + ")));")
        self.assertNotIn("<img", h)
        self.assertEqual(BTN.search(h).group(2), "s01")
        got = chg_h("SESS = " + js([sess(1, cwd="/w/app")]) + ";" + SRC["js/49h-overview-verdict.js"] + load({"s01": dict(vd("pass", 214), tfiles=1, tfrom=231)}),
                    "const real = ovcpSelect; ovcpSelect = (...a) => { CALLS.push(['ovcpSelect', a[0], a[1]]); real(...a); };"
                    " const box = El('div'); box.innerHTML = ovVdLine(SESS[0]); const b = find(box, 'ovvdc'); CALLS = []; clickOn(b);"
                    " OUT.push(CALLS, OVCP.open, OVCP.sid);")
        self.assertEqual(got, [[["ovcpSelect", "s01", True]], True, "s01"])                   # the layer on that session, never the work log or the diff popup

    def test_change_button_kept_on_repaint(self):
        v = dict(vd("pass", 214), tfiles=1)
        out = nrun(FAKE_DOM + "tlStateDot = () => '<i class=dot></i>'; var mainView = 'ov'; FEED = El('main'); var getJSON = () => new Promise(() => {});" + load({"s01": v})
                   + "SESS = " + js([sess(1)]) + "; ovPaint(); const a = find(FEED, 'ovvdc');" + load({"s01": dict(v, after=3, tfiles=2)})
                   + "ovPaint(); const b = find(FEED, 'ovvdc'); console.log(JSON.stringify([!!a && a === b, b.textContent]));")
        self.assertEqual(out, [True, "2 test files changed after the failure"])               # same node: focus and tooltip survive the poll

    # R2 ──────────────────────────────────────────────────────────────────────
    def test_unknown_and_none_never_ok_tone(self):
        runs = [None] + [{"s01": [[500, w, 0]]} for w in ("ok", "ng", "unk", "none")]
        cases = [(sess(1, plrun=[ran()] if r else []), vd(st, after=a), r) for st in ("unk", "none") for a in (0, 2, None) for r in runs]
        for (x, v, r), g in zip(cases, lines(cases)):
            self.assertIn(g["en"][0], ("mut", "err"), (v, r))
            if not r:
                self.assertNotRegex(g["ko"][1], "통과|PASS")
            if v["st"] == "unk":                                                              # a run gate that passed never hides it
                self.assertIn("Test result unknown", g["en"][1], r)
        self.assertNotRegex(nrun("LANG = 'ko'; console.log(JSON.stringify(['Test result unknown', 'No test record', 'Gate result unknown'].map(s => T(s)).join()));"), "통과|PASS|[A-Za-z]")

    def test_nothing_without_a_row(self):
        code = "const x = " + js(sess(1)) + ", out = [];"
        for pre in ("OVVD.d = null;", load({}), load({"s01": vd("pass", 3)}, ready=False), load({"s01": vd("later", 3)}), load({"s01": None}),
                    load({"s01": vd("pass", 3)}) + "OVVD.ok -= OVVD_KEEP + 1;"):              # the last: no good reply for too long
            code += pre + "out.push(ovVdLine(x));"
        code += load({"s01": vd("pass", 3)}) + "out.push(ovVdLine(Object.assign({}, x, {plat: 'cx'})), ovVdLine({sid: 'constructor'}), ovVdLine({}), ovVdLine(x) !== '', ovVdLine(Object.assign({}, x, {plat: 'cc'})) !== '');"
        self.assertEqual(nrun(code + "console.log(JSON.stringify(out));"), [""] * 9 + [True, True])

    # R3 ──────────────────────────────────────────────────────────────────────
    def test_pass_without_gate_card_and_side_row(self):
        x, ok = sess(1, plrun=[ran()]), vd("pass", 214, after=2)
        past = sess(1, plrun=[ran(end=950, rid=700, stages={"Design": DONE, "Ship": {"o": "fail"}}, past=[ran(stop=0)])])
        cases = [(x, ok, "none"), (x, ok, "unk"), (x, ok, "ok"), (x, ok, "ng"), (x, vd("unk"), "none"), (x, vd("none", at=None, after=None), "ok"), (x, vd("unk"), "ng"),
                 (x, vd("pass", 9), "none"), (x, vd("fail", 9, 1), "ok"), (x, vd("gfail"), "ng"),
                 (x, vd("pass", 9), "ok"),
                 (sess(1, plrun=[ran(), ran(rid=901, end=0, cur="Design", stages={"Design": {"o": "run"}}, name="other")]), vd("pass", 9), "ok"),   # an open run
                 (past, vd("pass", 9), "ok"), (sess(1), vd("pass", 9), "ok")]                            # newest run failed · no run at all
        got = [g["en"][:2] for g in lines([(q, v, {"s01": [[500, w, 0]]}) for q, v, w in cases])]
        self.assertEqual(got, [
            ("warn", "PASS · No gate · 214 tests passed · 2 files edited after"),
            ("warn", "PASS · Gate result unknown · 214 tests passed · 2 files edited after"),
            ("warn", "PASS · 214 tests passed · 2 files edited after"),
            ("err", "PASS · Gate failed · 214 tests passed · 2 files edited after"),
            ("mut", "PASS · No gate · Test result unknown · no edits recorded after"),
            ("mut", "PASS · Gate passed"),
            ("err", "PASS · Gate failed · Test result unknown · no edits recorded after"),
            ("mut", "PASS · No gate · 9 tests passed · no edits recorded after"),
            ("err", "PASS · 1 of 9 tests failed · no edits recorded after"),
            ("err", "PASS · Gate failed · no edits recorded after"),
            ("ok", "PASS · 9 tests passed · no edits recorded after"),
            ("ok", "9 tests passed · no edits recorded after"),
            ("ok", "9 tests passed · no edits recorded after"),
            ("ok", "9 tests passed · no edits recorded after")])
        # PASS needs exactly 0 edits after the run: some, unknown, missing or a run id that is not in the reply drop it
        for r in ([500, "ok", 1], [500, "ok", None], [500, "ok"], [500, "none", None], [500, "ok", "0"], [499, "ok", 0]):
            self.assertEqual(lines([(x, vd("pass", 9), {"s01": [r]})])[0]["en"][1], "9 tests passed · no edits recorded after", r)
        self.assertEqual(lines([(x, vd("unk", after=None), {"s01": [[500, "ok", 0]]})])[0]["en"][:2], ("mut", "PASS · Gate passed · Test result unknown · later edits unknown"))

        def row(w, ev="", r=None):
            runs = {"s01": [[500, w, None]]} if w else {}                                     # the side row needs no edit count
            h = nrun(DEFS + load({}, runs) + "EVROWS = " + (ev or "[]") + "; SESS = " + js([sess(1, plrun=[r or ran()])]) + "; console.log(JSON.stringify(ovHtml()));")
            return re.search(r'<button type=button class="ovrun fin".*?</button>', body(h, "ovpipe"), re.S).group(0)
        gate = "[{ts: 890, rc: 0, mode: 'full', steps: [{name: 'tests', rc: 0, n: 5}]}]"
        red = "[{ts: 890, rc: 1, mode: 'full', steps: [{name: 'tests', rc: 1, n: 5, failed: 1}]}]"
        word = re.compile(r'>PASS</span><span class="ovvr stat-w (is-\w+)">([^<]+)</span>')
        self.assertEqual([word.search(row(w)).groups() for w in ("none", "unk", "ng", "ok")],
                         [("is-idle", "No gate"), ("is-idle", "Gate result unknown"), ("is-fail", "Gate failed"), ("is-ok", "Gate passed")])
        self.assertNotIn("ovvr", row("ok", gate))                                             # the gate line already says it
        self.assertIn("gate PASS", row("ok", gate))
        bad = row("ok", red)                                                                  # a failed row beside our own passed gate is another session's
        self.assertIn("Gate passed", bad)
        self.assertNotIn("gate FAIL", bad)
        self.assertNotIn("gate PASS", row("ng", gate))                                        # and the reverse
        self.assertIn("gate FAIL", row("ng", red))
        for h in (row(""), row("none", r=ran(stages={"Design": DONE, "Ship": {"o": "fail"}}))):   # no answer from the server · not a PASS
            self.assertNotIn("ovvr", h)

    # R4 ──────────────────────────────────────────────────────────────────────
    def test_foreign_gate_row_not_drawn_for_ungated_pass(self):
        out = nrun(DEFS + "plEvCommits = () => [{h: 'abcdef1234', ct: 890}]; EVROWS = [{ts: 890, rc: 0, mode: 'full', steps: [{name: 'tests', rc: 0, n: 5}]}];"
                   "SESS = " + js([sess(1, plrun=[ran(stages={"Design": DONE, "Ship": dict(DONE, cm=[889])})])]) + "; const out = [];"
                   "for(const w of ['none', 'unk', 'ok', 'ng', '']){" + load({}) + " if(w) OVVD.d.runs = {s01: [[500, w, 0]]}; const h = ovHtml(); out.push([h.includes('gate PASS'), h.includes('commit abcdef1')]); }"
                   "console.log(JSON.stringify(out));")
        self.assertEqual(out, [[False, True], [False, True], [True, True], [False, True], [True, True]])   # the commit part stays

    def test_row_of_an_undeclared_gate_leaves_the_commit_only(self):
        row = "{ts: 890, rc: %d, mode: 'full', gk: ['%s'], steps: []}"
        out = nrun(DEFS + "plEvCommits = () => [{h: 'abcdef1234', ct: 890}]; SESS = " + js([sess(1, plrun=[ran(stages={"Design": DONE, "Ship": dict(DONE, cm=[889])})])]) + ";"
                   + load({}, {"s01": [[500, "ok", 0]]}) + "const out = []; for(const r of [[" + row % (1, "g2") + "], [" + row % (1, "g2") + ", " + row % (0, "g1") + "]]){ EVROWS = r; out.push(ovPipeBody(ovRuns(SESS, []))); }"
                   "EVGATES = {}; out.push(ovPipeBody(ovRuns(SESS, []))); console.log(JSON.stringify(out));")
        self.assertEqual([("gate FAIL" in h, "gate PASS" in h, "Gate passed" in h, "commit abcdef1" in h, "plevnr" in h) for h in out],
                         [(False, False, True, True, False), (False, True, False, True, False), (False, False, True, True, False)])

    # Card, poll, repaint ─────────────────────────────────────────────────────
    def test_card_line_place_and_escape(self):
        evil = dict(vd("pass", 3), n='<b>"' + SECRET, at="<i>")
        h = nrun(load({"s01": evil}) + "SESS = " + js([sess(1, git="↑2", now={"t": "Bash", "d": "x", "at": 990})]) + "; console.log(JSON.stringify(ovHtml()));")
        c = h[h.index('data-ovs="sid:s01"'):]
        self.assertNotIn(SECRET, h)                                                           # a count that is not a number is dropped, not drawn
        self.assertLess(c.index("ovpath"), c.index('class="ovvd'))
        self.assertLess(c.index('class="ovvd'), c.index("ovdt>"))                             # after the head lines, before the detail chips
        self.assertLess(c.index('class="ovvd'), c.index("<div class=ovsa>"))

    def test_poll_budget_failure_and_no_request_while_away(self):
        out = nrun("var mainView = 'ov', PAINTS = 0, REQ = [], NEXT = null; ovPaint = () => { PAINTS++; };"
                   "getJSON = u => { REQ.push(u); return NEXT ? Promise.resolve(NEXT) : Promise.reject(new Error('HTTP 404')); };"
                   "let CLK = 1000000; Date.now = () => CLK; const x = " + js(sess(1)) + ", out = [];"
                   "const step = async (ms, next) => { CLK += ms; NEXT = next; await ovVdPoll(CLK); out.push([REQ.length, PAINTS, ovVdLine(x) !== '']); };"
                   "const good = " + js({"ok": True, "ready": True, "rows": {"s01": vd("pass", 3)}, "runs": {}}) + ";"
                   "(async () => { await step(0, null); await step(100, good); await step(20000, good); await step(20000, good);"
                   " mainView = 'time'; await step(20000, good); mainView = 'ov'; document.hidden = true; await step(20000, good); document.hidden = false;"
                   " await step(20000, null); await step(61000, null);"
                   " const p = [ovVdPoll(CLK += 20000), ovVdPoll(CLK += 20000)]; await Promise.all(p); out.push(REQ.length); console.log(JSON.stringify([out, Array.from(new Set(REQ))])); })();"
                   .replace("getJSON = u", "var getJSON = u"))
        self.assertEqual(out[1], ["/api/session/verdict"])
        self.assertEqual(out[0], [
            [1, 0, False],                     # older server without the route: nothing drawn
            [1, 0, False],                     # inside the TTL: no request
            [2, 1, True], [3, 1, True],        # the same reply again: no repaint
            [3, 1, True], [3, 1, True],        # another tab, then a hidden page: no request
            [4, 1, True],                      # a failed poll keeps the last good reply …
            [5, 1, False],                     # … but not for longer than OVVD_KEEP
            6])                                # one request in flight

    def test_repaint_keeps_the_line_node(self):
        out = nrun(FAKE_DOM + "tlStateDot = () => '<i class=dot></i>'; var mainView = 'ov'; FEED = El('main'); var getJSON = () => new Promise(() => {});" + load({"s01": vd("pass", 214)})
                   + "SESS = " + js([sess(1, ctx=50000, win=200000)]) + "; ovPaint(); const a = find(FEED, 'ovvd');" + load({"s01": vd("pass", 214, after=2)})
                   + "SESS = " + js([sess(1, ctx=90000, win=200000)]) + "; ovPaint(); const b = find(FEED, 'ovvd'); console.log(JSON.stringify([a === b, OVVD.busy, b.textContent]));")
        self.assertEqual(out, [True, True, "214 tests passed · 2 files edited after"])   # same node: hover tooltip survives · ovPaint starts the poll

    def test_css_one_line_no_stripe_no_pill(self):
        css = re.sub(r"/\*.*?\*/", "", SRC["css/63d-overview-verdict.css"], flags=re.S)
        for p in ("flex:none", "white-space:nowrap", "overflow:hidden", "line-height:15px"):
            self.assertIn(p, re.search(r"\.ovvd\{([^}]*)\}", css).group(1))
        self.assertIn("text-overflow:ellipsis", re.search(r"\.ovvdx\{([^}]*)\}", css).group(1))
        btn = re.search(r"\.ovvdc\{([^}]*)\}", css).group(1)                                   # the change button: neutral text, cut before the result text
        for p in ("min-width:90px", "max-width:max-content", "border:0", "background:none", "color:var(--nx-t2", "text-overflow:ellipsis"):
            self.assertIn(p, btn)
        rest = "\n".join(ln for ln in css.splitlines() if not ln.startswith(".ovvdc"))
        self.assertNotRegex(rest, r"border(-left)?:|#[0-9a-fA-F]{3}|(?<![-\w])color:")         # the line's colours come from .stat-w only
        self.assertNotRegex(css, r"--stat-|border-left")


if __name__ == "__main__":
    unittest.main()
