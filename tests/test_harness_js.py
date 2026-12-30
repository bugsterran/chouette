"""Pipeline tab «Harness» view (web/js/47b-harness.js): node --check, lane order, escaping, gate report (#27 R1-R5), no /api/tools/file fetch on paint."""
import json
import os
import re
import subprocess
import unittest

from tests._i18n_js import i18n_switch

from tests._load import ROOT
from tests._node import node_e

_F = os.path.join(ROOT, "web", "js", "47b-harness.js")
# R4: KPI tile = «label n» button; groups (key, class on the number, number)
_TILE = r'class="hnrepn hnrepn-(\w+)"[^>]*><span>.*?</span> <b((?: class="[^"]*")?)>(\d+)</b>'
_STUB = """
const NOW = 1790000000000; Date.now = () => NOW;   // fixed clock: HN.at below is set from NOW, so the data reads as fresh
var LANG = 'ko', mainView = 'pipe', PLVIEW = 'harness', SESS = [], URLS = [], PAINTS = 0;
const PLS = {proj: '/w/a'};
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
function stamp(s){ return 'T' + s; } function fmtTok(n){ return String(n); }
function lsGet(k, d){ return d; } function lsSet(){} function plPaint(){ PAINTS++; } function setMainView(){}
function strShort(p){ return p.split('/').pop(); } function strProjList(){ return [{p: '/w/a'}]; }
function getJSON(u){ URLS.push(u); return new Promise(() => {}); }
function fetch(u){ URLS.push(u); return new Promise(() => {}); }
const AILG = {cc: ['클로드', '<svg>c</svg>'], cx: ['Codex', '<svg>x</svg>'], gm: ['Gemini', '<svg>g</svg>']};
const AILG_NA = '<svg>na</svg>';
function platName(k){ return AILG[k] ? AILG[k][0] : String(k); }
"""


def _js(body):
    with open(_F, encoding="utf-8") as f:   # the whole file: it is self-contained apart from the stubs above
        src = _STUB + i18n_switch() + "const document = {addEventListener(){}};\n" + f.read() + "\n" + body
    return json.loads(subprocess.run(node_e(src), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def _js_tools(body):
    """Like _js, with web/js/47-tools.js loaded first (the «Tools» view that hosts «Config map» and the joined skill/MCP rows)."""
    src = _STUB + i18n_switch() + "const document = {addEventListener(){}};\n"
    for p in (os.path.join(ROOT, "web", "js", "47-tools.js"), _F, os.path.join(ROOT, "web", "js", "47u-harness-common.js")):
        with open(p, encoding="utf-8") as f:
            src += f.read() + "\n"
    return json.loads(subprocess.run(node_e(src + body), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def _js_doc(body):
    """Like _js, but `document` records listeners (LST), querySelector calls (QS) and focus options (FOC)."""
    doc = ("const LST = {}, QS = [], FOC = []; const CSS = {escape: s => s};"
           " const document = {addEventListener(t, f){ (LST[t] = LST[t] || []).push(f); }, querySelector(s){ QS.push(s); return {focus(o){ FOC.push(o); }}; }};\n")
    with open(_F, encoding="utf-8") as f:
        src = _STUB + i18n_switch() + doc + f.read() + "\n" + body
    return json.loads(subprocess.run(node_e(src), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


class Harness(unittest.TestCase):
    def test_node_check(self):
        subprocess.run(["node", "--check", _F], check=True)

    def test_lane_order(self):
        ev = [{"ev": "Stop", "hooks": [{"cmd": "a"}]}, {"ev": "SessionStart", "hooks": [{"cmd": "b"}]},
              {"ev": "Zeta", "hooks": [{"cmd": "c"}]}, {"ev": "PreToolUse", "hooks": []}]
        r = _js("console.log(JSON.stringify(hnLanes(%s).map(c => [c.evs.join('/'), c.hooks.length])))" % json.dumps(ev))
        self.assertEqual(r, [["SessionStart", 1], ["UserPromptSubmit", 0], ["PreToolUse", 0], ["", 0], ["PostToolUse", 0],
                             ["Stop/SubagentStop", 1], ["PreCompact/PostCompact", 0], ["Notification", 0], ["Zeta", 1]])

    def test_chip_escapes(self):
        h = {"scope": "<s>", "src": "/x/<b>.json", "matcher": "<img onerror=1>", "cmd": "python3 /h/\"q<x>.py", "timeout": "<9>",
             "eff": "<e>", "n": "<n>", "last": 5}
        out = _js("console.log(JSON.stringify(hnChip(%s)))" % json.dumps(h))
        self.assertNotIn("<img", out)
        self.assertNotIn("<x>", out)
        self.assertNotIn("<9>", out)
        self.assertNotIn("<n>", out)
        self.assertNotIn("<s>", out)
        self.assertIn("hne-unknown", out)   # unknown effect value never reaches the class attribute
        self.assertIn("&lt;img onerror=1&gt;", out)

    def test_reconnect_tip_and_dup_scope(self):
        r = _js("console.log(JSON.stringify([hnStat({status: 'ok', last: 0, fail_at: 5, ok_at: 9})[0],"
                " hnVdTxt({why: 'dup', lvl: 'check', vp: {srcs: ['user', 'project-local', 'x']}})]))")
        self.assertIn('title="재연결됨: T9 · 이전 실패: T5"', r[0])
        self.assertNotIn("실패 기록 없음", r[0])
        self.assertEqual(r[1], "같은 명령이 한 번 더 등록됨 (사용자, 프로젝트 로컬, x)")

    def test_chip_desc(self):
        r = _js("console.log(JSON.stringify([hnChip({cmd: 'a.py', desc: 'blocks <b>rm</b> \"x\"'}), hnChip({cmd: 'a.py', desc: ''}),"
                " hnChip({cmd: 'a.py'})]))")
        self.assertNotIn("hncd", r[0])   # tooltip only, no inline line
        self.assertNotIn("<b>rm", r[0])
        self.assertIn('title="blocks &lt;b&gt;rm&lt;/b&gt; &quot;x&quot;\na.py"', r[0])
        self.assertIn('title="a.py"', r[1])
        self.assertIn('title="a.py"', r[2])

    def test_clickable_only_with_ref(self):
        r = _js("console.log(JSON.stringify([hnChip({cmd: 'a.py', eff: 'block', open: 'h:Stop:0\"><x>'}), hnChip({cmd: 'b', eff: 'ext', open: ''}),"
                " hnRules([{path: '/r', order: 1, open: 'r:0'}, {path: '/s', order: 2}]),"
                " hnAgents([{name: 'a', scope: 'user', open: 'a:a'}, {name: 'b', scope: '', open: ''}])]))")
        self.assertIn('class="hnc hne-block hnco" data-hnref="h:Stop:0&quot;&gt;&lt;x&gt;"', r[0])
        self.assertNotIn("data-hnref", r[1])
        self.assertNotIn("hnco", r[1])
        self.assertEqual(r[2].count("data-hnref"), 1)
        self.assertIn('data-hnref="r:0"', r[2])
        self.assertEqual(r[3].count("data-hnref"), 1)
        self.assertIn('data-hnref="a:a"', r[3])

    def test_open_uses_code_window(self):
        # hnOpen fetches by ref and hands the text to 81's code window; a failed read opens it with the message.
        body = ("const OPENED = [], SET = []; function strPopOpenText(f){ OPENED.push([f, URLS.length]); } function strPopTextSet(f){ SET.push(f); }"
                " fetch = u => { URLS.push(u); const j = u.includes('bad') ? {ok: false, msg: 'bad ref'}"
                " : {ok: true, name: 'g.py', path: '~/h/g.py', text: 'x', lang: 'python'};"
                " return Promise.resolve({status: u.includes('bad') ? 400 : 200, json: () => Promise.resolve(j)}); };"
                " (async () => { await hnOpen('h:Stop:0', ' guard.py '); await hnOpen('a:bad'); console.log(JSON.stringify({u: URLS, o: OPENED, s: SET})); })();")
        r = _js(body)
        self.assertEqual(r["u"], ["/api/harness/file?plat=cc&proj=%2Fw%2Fa&ref=h%3AStop%3A0", "/api/harness/file?plat=cc&proj=%2Fw%2Fa&ref=a%3Abad"])
        self.assertEqual(r["o"][0], [{"key": "cc\n/w/a\nh:Stop:0", "name": "guard.py", "text": "불러오는 중…"}, 0])   # card name, opened before the fetch
        self.assertEqual(r["o"][1][0]["name"], "a:bad")   # no name -> ref
        self.assertEqual(r["s"][0], {"key": "cc\n/w/a\nh:Stop:0", "name": "g.py", "path": "~/h/g.py", "text": "x", "lang": "python"})
        self.assertEqual(r["s"][1]["key"], "cc\n/w/a\na:bad")
        self.assertIn("잘못된 파일 참조", r["s"][1]["text"])   # 4xx body msg kept and mapped to a T() key

    def test_server_msgs_translated(self):
        r = _js("console.log(JSON.stringify([hnMsg('unknown project'), hnMsg('bad days'), hnMsg('파일이 너무 큽니다.'), hnMsg('')]))")
        self.assertEqual(r, ["알 수 없는 프로젝트", "잘못된 기간", "파일이 너무 큽니다.", ""])
        with open(os.path.join(ROOT, "web", "js", "06-i18n-x.js"), encoding="utf-8") as f:
            x = f.read()
        for k in ("알 수 없는 프로젝트", "잘못된 기간", "잘못된 파일 참조", "열 수 있는 파일이 없습니다.", "파일이 너무 큽니다.",
                  "텍스트 파일이 아닙니다.", "파일이 없습니다."):
            self.assertIn(": '%s'" % k, x)   # I18N.ko value

    def test_other_events_open_state(self):
        ev = json.dumps([{"ev": "Zeta", "hooks": [{"cmd": "c"}]}])
        r = _js("const a = hnLaneHtml(%s); HN.exOpen = true; console.log(JSON.stringify([a, hnLaneHtml(%s)]))" % (ev, ev))
        self.assertIn("<details class=hnex><summary", r[0])
        self.assertIn("<details class=hnex open><summary", r[1])
        with open(os.path.join(ROOT, "web", "js", "48-pipeline.js"), encoding="utf-8") as f:
            self.assertIn("fe.closest('.hnw')) return;", f.read())   # poll repaint skipped while a chip/row has focus

    def test_code_window_entry(self):
        with open(os.path.join(ROOT, "web", "js", "81-structure-panel.js"), encoding="utf-8") as f:
            sp = f.read()
        self.assertIn("function strPopOpenText(f)", sp)
        self.assertIn("if(sp.text) return ['x', sp.text.key ||", sp)
        self.assertIn("function strPopTextSet(f)", sp)   # one window per file
        self.assertIn("body.innerHTML = strCodeTable(q.text, q.lang, 1);", sp)   # hl() escapes every token
        with open(_F, encoding="utf-8") as f:
            self.assertNotIn("hnfv", f.read())

    def test_legend(self):
        data = {"ok": True, "events": [], "rules": [], "agents": [], "counts": {}}
        h = _js("HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; console.log(JSON.stringify(hnCfgHtml(PLS.proj)))" % json.dumps(data))
        self.assertIn("class=hnlg", h)
        for k in ("inject", "block", "log", "ext", "bin"):
            self.assertIn('class="hnef hne-%s"' % k, h)
        self.assertIn("응답 종료 순서로 훅이 돈다", h)
        self.assertLess(h.index("훅 흐름"), h.index("hnlg"))
        self.assertLess(h.index("hnlg"), h.index("class=hnl>"))

    def test_no_tool_file_fetch_on_paint(self):
        data = {"ok": True, "events": [{"ev": "PreToolUse", "hooks": [{"scope": "user", "cmd": "/h/guard.py", "eff": "block", "n": 3}]}],
                "rules": [{"path": "/w/a/AGENTS.md", "size": 900, "order": 1}],
                "agents": [{"name": "impl", "scope": "project", "pipes": [{"pipe": "change", "stage": "구현"}], "n": 2}],
                "counts": {"skill": 1, "cmd": 2, "mcp": 3}, "scanning": False}
        body = ("HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; const h1 = hnHtml() + hnCfgHtml(PLS.proj); HN.data = {}; const h2 = hnHtml();"
                "console.log(JSON.stringify({urls: URLS, html: h1.includes('guard.py'), wait: h2.includes('불러오는 중'),"
                " chips: h1.includes('data-hnp') || h1.includes('토큰 리포트')}))") % json.dumps(data)
        r = _js(body)
        self.assertTrue(r["html"])
        self.assertTrue(r["wait"])
        self.assertFalse(r["chips"])   # header and project chips belong to the pipeline tab
        self.assertTrue(r["urls"])
        self.assertTrue(all(u.startswith("/api/harness?plat=cc&proj=") for u in r["urls"]), r["urls"])
        self.assertFalse(any("/api/tools/file" in u for u in r["urls"]))

    def test_mcp_skill_boxes(self):
        mc = [{"name": "<m>", "scope": "user", "transport": "http", "on": True, "n": 4, "last": 7, "open": "x:1"},
              {"name": "off", "scope": "project", "plug": "<p>", "transport": "<t>", "on": False}]
        sk = [{"name": "s<b>", "scope": "user", "open": "s:1\"", "n": 2, "pipes": [{"pipe": "<pp>", "stage": "<st>"}]},
              {"name": "t", "scope": "user", "open": ""},
              {"name": "pk", "scope": "plugin", "plug": "<plug>", "on": False, "open": "s:2", "pipes": []}]
        r = _js("console.log(JSON.stringify([hnTools(%s), hnSkills(%s), hnSkills([]), hnToolBox(undefined, 'a', 'b')]))"
                % (json.dumps(mc), json.dumps(sk)))
        self.assertNotIn("<m>", r[0])
        self.assertNotIn("<p>", r[0])
        self.assertNotIn("<t>", r[0])
        self.assertIn("&lt;m&gt;", r[0])
        self.assertIn("hntr-http", r[0])
        self.assertNotIn("hntr-&lt;", r[0])   # unknown transport never reaches the class attribute
        self.assertNotIn("data-hnref", r[0])   # MCP rows are not clickable
        self.assertEqual(r[0].count("hnoff"), 2)   # row class + badge, only on the off row
        self.assertIn("꺼짐", r[0])
        self.assertIn('title="T7"', r[0])
        self.assertIn("4회", r[0])
        self.assertNotIn("s<b>", r[1])
        self.assertNotIn("<pp>", r[1])
        self.assertNotIn("<plug>", r[1])
        self.assertIn("&lt;pp&gt; · &lt;st&gt;", r[1])
        self.assertEqual(r[1].count("data-hnref"), 2)   # only rows with an open ref
        self.assertIn('data-hnref="s:1&quot;"', r[1])
        self.assertIn('data-hnref="s:2"', r[1])
        self.assertEqual(r[1].count("파이프라인에 없음"), 1)   # "t" has no pipes key (other platforms): empty cell
        self.assertIn('<span class=hnps></span>', r[1])
        self.assertLess(r[1].index(">s&lt;b&gt;<"), r[1].index(">t<"))
        o = _js("console.log(JSON.stringify(hnSkills([{name: 'a', scope: 'user'}, {name: 'b', scope: 'user', n: 1}])))")
        self.assertLess(o.index(">b<"), o.index(">a<"))   # no pipes key: used only when n > 0
        self.assertNotIn("파이프라인에 없음", o)
        q = _js("console.log(JSON.stringify(hnSkills([{name: 'c1', scope: 'user', n: 5, pipes: []}, {name: 'z', scope: 'user', pipes: []},"
                " {name: 'l1', scope: 'user', pipes: [{pipe: 'p', stage: 's'}]}, {name: 'c2', scope: 'user', n: 1, pipes: []},"
                " {name: 'off', scope: 'user', on: false, pipes: [{pipe: 'p', stage: 't'}]}])))")
        self.assertEqual([q.index(">%s<" % n) for n in ("l1", "off", "c1", "c2", "z")],
                         sorted(q.index(">%s<" % n) for n in ("l1", "off", "c1", "c2", "z")))   # linked, counted, rest; stable
        self.assertLess(q.index("class=hnps", q.index(">off<")), q.index("hnoffb"))   # 꺼짐 after the chip cell, not before it
        self.assertNotIn("hntl", r[1])   # ⚠.hntl overrides the 52px badge column
        self.assertIn("꺼짐", r[1])
        self.assertEqual(r[1].count('class="hnar hnoff'), 1)
        self.assertIn("없음", r[2])
        self.assertEqual(r[3], "")

    def test_mcp_status_dot(self):
        mc = [{"name": "a", "scope": "user", "status": "fail", "err": "<E>", "fail_at": 5, "last": 3},
              {"name": "b", "scope": "user", "status": "ok", "last": 9, "fail_at": 4}, {"name": "c", "scope": "user", "status": "<x>"},
              {"name": "d", "scope": "user", "status": "ok", "last": 0}]
        r = _js("console.log(JSON.stringify([hnTools(%s), hnSkills(%s)]))" % (json.dumps(mc), json.dumps(mc)))
        self.assertEqual((r[0].count("hnst-fail"), r[0].count("hnst-ok"), r[0].count("hnst-none")), (1, 2, 1))
        self.assertIn("마지막 실패: T5 · &lt;E&gt;", r[0])
        # 'ok' never claims success: the call result is not read
        self.assertIn("마지막 호출: T9 (결과는 확인하지 않음) · 이전 실패: T4", r[0])
        self.assertNotIn("성공", r[0])
        self.assertIn('title="30일 동안 호출 없음"', r[0])   # last = 0 must not render as a date; the window is named, never «never»
        self.assertEqual(r[0].count("hnfailb"), 1)   # one «연결 실패» badge; tooltips may say it too
        self.assertNotIn("<E>", r[0])
        self.assertNotIn("hnst", r[1])   # skills carry no status

    def test_mcp_auth_status(self):
        a, f = _js("LANG = 'en'; console.log(JSON.stringify([hnTools([{name: 'a', scope: 'user', status: 'auth', fail_at: 4}]), hnTools([{name: 'a', scope: 'user', status: 'zz'}])]))")
        self.assertIn('<em class=hnsc title="Login needed · earlier failure: T4">Login needed</em>', a)
        self.assertNotIn("hnfailb", a)
        self.assertIn("hnst-none", a)
        self.assertNotIn("Login needed", f)

    def test_hook_count_keys(self):
        """over · qwhy · tdef · bg: drawn when set, today's chip when missing, false or 0."""
        base = {"cmd": "a.py", "nsrc": "otel", "nfrom": "2026-12-01", "n": 7}
        rows = [base, dict(base, over=True), dict(base, over=False, tdef=0, bg=False, qwhy=""), dict(base, tdef=600, bg=True), dict(base, tdef=600, timeout=5)]
        h = _js("LANG = 'en'; console.log(JSON.stringify(%s.map(x => hnChip(x))))" % json.dumps(rows))
        self.assertIn('title="Firings this matcher fits, all projects, since 2026-12-01 (Claude Code telemetry)'
                      ' · A hook added later also counts firings from before it was added.">7×', h[0])
        self.assertIn("some may be counted twice\">≤ 7×", h[1])
        self.assertEqual(h[2], h[0])
        self.assertIn("* · 600s (default) · runs in background</span>", h[3])
        self.assertIn("* · 5s</span>", h[4])
        q = _js("LANG = 'en'; console.log(JSON.stringify(['amb', 'proj', 'few', '', undefined, 'toString'].map(w => hnChip({cmd: 'a', n: null, quiet: 1, qwhy: w}))))")
        for x, t in zip(q, ("MCP tool or agent", "project hook", "too few days") + ("Runs without output are not recorded",) * 3):
            self.assertIn(t, x)
            self.assertIn(">?</i>", x)
        s = _js("LANG = 'en'; console.log(JSON.stringify(hnSum([{ev: 'Stop', hooks: %s}])))" % json.dumps([dict(base, over=True), dict(base, n=2)]))
        self.assertNotIn("9", s)   # one firing runs many hooks: a sum of runs counts nothing
        self.assertNotIn(" runs<", s)
        self.assertIn("most runs: a.py Stop ≤ 7×", s)

    def test_count_outside_telemetry_is_a_floor(self):
        rows = [{"cmd": "a.py", "nsrc": "", "n": 5}, {"cmd": "a.py", "nsrc": "otel", "nfrom": "2026-12-01", "n": 5}, {"cmd": "a.py", "nsrc": "", "n": None, "quiet": 1}]
        rec, otel, none = _js("LANG = 'en'; console.log(JSON.stringify(%s.map(x => hnChip(x))))" % json.dumps(rows))
        self.assertIn('title="Only runs that left a record">≥ 5×</i>', rec)
        self.assertIn('>5×</i>', otel)
        self.assertNotIn("left a record", otel)
        self.assertIn(">?</i>", none)
        self.assertNotIn("≥", none)

    def test_shared_time_is_said_on_the_row(self):
        base = {"cmd": "a.py", "nsrc": "otel", "n": 60}
        c = {"runs": 60, "avg": 4200, "blk": 0, "out": 1, "k": 1}
        x, plain = _js("LANG = 'en'; console.log(JSON.stringify(%s.map(x => hnChip(x))))" % json.dumps([dict(base, cost=dict(c, x=1)), dict(base, cost=c)]))
        self.assertIn('title="avg 4200 ms per firing over 60 firings, all projects">time shared with other projects&#39; hooks<', x)
        self.assertNotIn("time shared", plain)

    def test_count_headers_name_all_projects(self):
        some = {"ok": True, "events": [{"ev": "Stop", "hooks": [{"cmd": "c.sh", "n": 3}]}], "rules": [], "agents": [{"name": "a", "n": 0}],
                "mcps": [{"name": "m", "n": 1}], "skills": [{"name": "s", "n": 2}]}
        none = {"ok": True, "events": [{"ev": "Stop", "hooks": [{"cmd": "c.sh", "n": None}]}], "rules": [], "agents": [{"name": "a", "n": None}],
                "mcps": [{"name": "m", "n": None}], "skills": []}
        a, b = _js("LANG = 'en'; HN.at[hnKey('/w/a')] = NOW; const f = d => { HN.data[hnKey('/w/a')] = d; return hnCfgHtml(PLS.proj); };"
                   " console.log(JSON.stringify([f(%s), f(%s)]))" % (json.dumps(some), json.dumps(none)))
        for t in ("Hook flow", "Agents ↔ pipelines", "MCP servers", "Skills"):
            self.assertRegex(a, r"flex-wrap:wrap\"><b>%s</b> <i>[^<]*counts = all projects, last 30 days</i>" % t)
        self.assertIn("<i>effects are estimates</i>", b)   # platform without run records: no window claimed
        self.assertNotIn("counts =", b)

    def test_unchecked_incident_label(self):
        h = _js("LANG = 'en'; console.log(JSON.stringify(hnInc({state: 'unchecked', fail: {}, pass: {}})))")
        self.assertIn('stat-w is-idle" title="No commit was found for this PASS, or git did not answer.">Not verified (no commit found)</b>', h)
        self.assertNotIn("hntrs-ok", h)
        self.assertNotIn("is-ok", h)
        self.assertNotIn("uncommitted", h)

    def test_person_tile_needs_a_pipeline(self):
        f = lambda p: _js("console.log(JSON.stringify(hnReport(%s)))" % json.dumps({"report": dict(self._REPORT, **p)}))
        for p in ({}, {"person": {"pipes": [], "runs": 0}}):
            self.assertNotIn("hnrepn-person", f(p))   # no bug-fix pipeline declared: not measured, not 0
        self.assertRegex(f({"person": {"pipes": ["bugfix"], "runs": 0}}), r'hnrepn-person"[^>]*><span>[^<]*</span> <b>0</b>')
        stale = _js("HN.tile = 'person'; console.log(JSON.stringify(hnReport(%s)))" % json.dumps({"report": self._REPORT}))
        self.assertIn("data-hncpc=fast", stale)   # a filter whose tile is gone hides nothing

    def test_verdict_text_keys(self):
        """def · chars · agent kind: each present, missing and false."""
        sb = lambda **k: {"lvl": "check", "why": "slow_block", "vp": dict({"ev": "Stop", "timeout": 600}, **k)}
        rb = lambda **k: {"lvl": "check", "why": "rule_big", "vp": dict({"bytes": 52000}, **k)}
        v = _js("LANG = 'en'; console.log(JSON.stringify(%s.map(x => hnVdTxt(x))))" % json.dumps([sb(), sb(**{"def": False}), sb(**{"def": True}), rb(), rb(chars=41000)]))
        self.assertEqual(v[:3], ["can hold Stop for up to 600 s"] * 2 + ["can hold Stop for up to 600 s (default)"])
        self.assertEqual(v[3], "large rule file (52000B) — loaded into every session")
        self.assertEqual(v[4], "large rule file (41000 characters) — over 40,000 characters, the limit at a 200K context window")
        ref = {"vd": {"lvl": "bad", "why": "ref_missing", "vp": {"pipe": "p", "stage": "s"}}, "name": "x", "scope": ""}
        a, k = _js("LANG = 'en'; console.log(JSON.stringify([hnAgents([%s]), hnSkills([%s])]))" % ((json.dumps(ref),) * 2))
        self.assertIn("no agent file with this name found (built-in ones are not listed)", a)
        self.assertIn("uses it, but it is not defined", k)
        # the stage shows its display name (48c plgShow), the saved Korean title stays out of the English text
        ref["vd"]["vp"]["stage"] = "\ubc30\ud3ec"
        for out in _js("LANG = 'en'; globalThis.plgShow = t => t === '\ubc30\ud3ec' ? 'Publish' : t; console.log(JSON.stringify([hnAgents([%s]), hnSkills([%s])]))" % ((json.dumps(ref),) * 2)):
            self.assertIn("pipeline p · Publish", out)
            self.assertNotIn("\ubc30\ud3ec", out)
        n = _js("LANG = 'en'; console.log(JSON.stringify(hnVdTxt({why: 'never_ran', lvl: 'check', vp: {days: 9}})))")
        self.assertEqual(n, "no firing this matcher fits in 9 days (all projects)")

    def test_unchecked_catches_are_not_zero(self):
        tiles = lambda c: re.findall(r"hnrepn-(held|again)\"[^>]*><span>.*?</span> <b([^>]*)>([^<]*)</b>",
                                     _js("console.log(JSON.stringify(hnReport({report: {counts: %s}})))" % json.dumps(c)))
        self.assertEqual(tiles({"caught": 5, "held": 0, "again": 0, "checked": 0}), [("held", "", "–"), ("again", "", "–")])
        self.assertEqual(tiles({"caught": 0, "held": 0, "again": 0, "checked": 0}), [("held", "", "0"), ("again", "", "0")])
        self.assertEqual(tiles({"caught": 5, "held": 0, "again": 0}), [("held", "", "0"), ("again", "", "0")])   # older server

    def test_unknown_dirty_is_said(self):
        r = _js("LANG = 'en'; console.log(JSON.stringify([null, undefined, false, true].map(d => hnRes([{ts: 1, rc: 0, head: 'a', dirty: d}]))))")
        self.assertEqual(["changes not checked" in x for x in r], [True, False, False, False])
        self.assertEqual(["uncommitted changes" in x for x in r], [False, False, False, True])

    def test_plat_lane_grouping(self):
        ev = [{"ev": "BeforeTool", "lane": "PreToolUse", "hooks": [{"cmd": "a.py", "n": None}]},
              {"ev": "Notification", "lane": "", "hooks": [{"cmd": "b.py"}]},
              {"ev": "BeforeModel", "lane": "", "hooks": [{"cmd": "c.py"}]},
              {"ev": "Stop", "hooks": [{"cmd": "d.py", "n": 0}]}]
        r = _js("const c = hnLanes(%s); console.log(JSON.stringify({cols: c.map(x => [x.evs, x.hooks.map(h => h.ev)]), "
                "html: hnLaneHtml(%s)}))" % (json.dumps(ev), json.dumps(ev)))
        cols = dict((tuple(e), h) for e, h in r["cols"])
        self.assertEqual(cols[("PreToolUse",)], ["BeforeTool"])
        self.assertEqual(cols[("Stop", "SubagentStop")], ["Stop"])           # cc rows (no lane) group by ev
        self.assertEqual(cols[("BeforeModel", "Notification")], ["BeforeModel", "Notification"])   # lane "" folds
        self.assertEqual(cols[("Notification",)], [])
        self.assertIn("BeforeTool · ", r["html"])   # native name shown on a lane chip
        self.assertIn('<i class="hncr"></i>', r["html"])   # n null = blank
        self.assertIn('<i class="hncr" title="기록을 남긴 실행만 집계">—</i>', r["html"])   # n 0 = dash

    def test_group_count_marked(self):
        r = _js("console.log(JSON.stringify([hnChip({cmd: 'a.py', n: null, quiet: 1}), hnChip({cmd: 'b.py', n: 4, last: 3}), hnChip({cmd: 'c.py', n: null})]))")
        self.assertIn('<i class="hncr hncrg" title="출력 없는 실행은 기록되지 않아 횟수를 알 수 없음">?</i>', r[0])
        self.assertIn('title="기록을 남긴 실행만 집계 · T3">≥ 4회', r[1])
        self.assertIn('<i class="hncr"></i>', r[2])   # other platforms: no records, no tooltip

    def test_fold_long_lists(self):
        ag = [{"name": "a%d" % i, "scope": "user", "pipes": [], "n": 0} for i in range(5)] + [{"name": "used", "scope": "user", "pipes": [{"pipe": "p", "stage": "s"}]}]
        sk = [{"name": "s%d" % i, "scope": "user", "n": 1 if i == 9 else 0} for i in range(10)]
        sk[4]["pipes"] = [{"pipe": "p", "stage": "s"}]
        r = _js("const a = hnAgents(%s); HN.fold.sk = true; console.log(JSON.stringify([a, hnSkills(%s), hnTools(%s)]))"
                % (json.dumps(ag), json.dumps(sk), json.dumps(sk)))
        self.assertLess(r[0].index("used"), r[0].index("<details"))   # used agent first, outside the fold
        self.assertIn("나머지 5개", r[0])
        self.assertNotIn("<details class=hnmore data-hnmore=ag open", r[0])
        self.assertIn("data-hnmore=sk open", r[1])                      # open state survives a repaint
        self.assertLess(r[1].index(">s9<"), r[1].index("<details"))
        self.assertLess(r[1].index(">s4<"), r[1].index(">s9<"))       # used rows keep server order
        self.assertIn("나머지 8개", r[1])
        self.assertNotIn("<details", r[2])                              # MCP list never folds

    def test_plat_switch(self):
        base = {"ok": True, "events": [], "rules": [], "agents": [], "counts": {}, "mcps": [], "skills": []}
        one = _js("HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; HN.plats = ['cc']; console.log(JSON.stringify(hnHtml()))" % json.dumps(base))
        self.assertNotIn("data-hnplat", one)
        sw = _js("console.log(JSON.stringify(hnPlatSwitch(['cc', 'cx', 'gm'])))")
        self.assertEqual(sw.count("data-hnplat"), 3)
        self.assertIn('aria-label="Codex"', sw)
        import re
        text = re.sub(r"<[^>]*>", "", sw)   # visible text only
        for nm in ("Codex", "Gemini", "클로드", "Claude"):
            self.assertNotIn(nm, text)
        self.assertIn('class="hnpb ailg-cc on"', sw)
        new = _js("console.log(JSON.stringify(hnPlatSwitch(['cc', 'zz'])))")   # unknown CLI: neutral mark, never Claude's
        self.assertIn('class="hnpb ailg-na" data-hnplat="zz" title="zz"', new)
        self.assertEqual(new.count("<svg>c</svg>"), 1)

    def test_mcp_skill_missing_fields(self):
        data = {"ok": True, "events": [], "rules": [], "agents": [], "counts": {}}   # Codex: Claude Code shows these rows in the Tools list
        h = _js("HN.plat = 'cx'; HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; console.log(JSON.stringify(hnCfgHtml(PLS.proj)))" % json.dumps(data))
        self.assertNotIn("MCP 서버", h)
        data.update(mcps=[], skills=[{"name": "sk", "scope": "user"}])
        h = _js("HN.plat = 'cx'; HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; console.log(JSON.stringify(hnCfgHtml(PLS.proj)))" % json.dumps(data))
        self.assertIn("MCP 서버", h)
        self.assertIn(">sk<", h)

    def test_flow_summary(self):
        ev = [{"ev": "PreToolUse", "hooks": [{"cmd": "python3 /h/guard.py", "n": 5, "eff": "block"}, {"cmd": "b.sh", "n": None, "eff": "inject"}]},
              {"ev": "Stop", "hooks": [{"cmd": "c.sh", "n": 3, "eff": "inject"}, {"cmd": "<q>.sh", "quiet": True, "eff": "log"}]}]
        h = _js("console.log(JSON.stringify(hnSum(%s)))" % json.dumps(ev))
        for t in ("훅 4개", "기록 없음 2", "차단 가능 1", "가장 많이 실행된 훅: guard.py PreToolUse ≥ 5회", "b class=warn"):
            self.assertIn(t, h)
        self.assertNotIn("8", h)   # no sum of runs
        ev[0]["hooks"][0]["eff"] = "log"
        self.assertNotIn("warn", _js("console.log(JSON.stringify(hnSum(%s)))" % json.dumps(ev)))

    def test_flow_fold(self):
        data = {"ok": True, "events": [{"ev": "Stop", "hooks": [{"cmd": "c.sh", "n": 3}]}], "rules": [], "agents": []}
        pre = "HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW;" % json.dumps(data)
        a, b = _js(pre + " const a = hnCfgHtml(PLS.proj); HN.flowOpen = false; console.log(JSON.stringify([a, hnCfgHtml(PLS.proj)]))")
        self.assertIn("<details class=hnflow data-hnflow open><summary>", a)
        self.assertIn("<details class=hnflow data-hnflow><summary>", b)
        summ = a.split("data-hnflow open><summary>", 1)[1].split("</summary>", 1)[0]
        self.assertIn("훅 흐름", summ)
        self.assertIn("class=hnsum", summ)
        self.assertNotIn("class=hnl>", summ)

    def test_verdict_line_and_rows(self):
        from chouette import demo
        code, d = demo._demo_harness(1e9, "/api/harness")
        self.assertEqual(code, 200)
        whys = set()
        for rows in [h for e in d["events"] for h in e["hooks"]], d["rules"], d["agents"], d["mcps"], d["skills"]:
            whys.update(r["vd"]["why"] for r in rows if r.get("vd"))
        self.assertEqual(whys, {"hook_missing", "mcp_fail", "ref_missing", "idle", "dup", "slow_block", "rule_big",
                                "slow", "no_effect"})   # demo shows every code (#28 R1 slow · R3 no_effect)
        vc = d["verdict"]   # level counts come from the server, so new codes do not re-pin them here
        self.assertEqual(demo._demo_harness(1e9, "/api/harness/file")[0], 404)
        d["agents"][1]["vd"]["vp"]["pipe"] = "<x>"
        d["mcps"][0]["vd"] = {"lvl": "<bad>", "why": "mcp_fail", "id": "v9"}   # unknown lvl is ignored, never reaches a class
        # R3: Claude Code skill/MCP rows live in the Tools tab list, so count over both views (Harness «Config map» fold + list): every count has a row.
        from chouette import demo_tools
        _, tl = demo_tools._demo_tools(1e9, "/api/tools", "")
        hh, h = _js_tools("HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; TOOLS = %s; toolsAt = NOW;"
                          " const box = {innerHTML: '', querySelector(){ return null; }}; paintTools(box); console.log(JSON.stringify([hnHtml(), box.innerHTML]))"
                          % (json.dumps(d), json.dumps(tl)))
        self.assertIn('data-hnvdgo=bad', h)   # the list repeats the check line so stepping continues there
        self.assertNotIn("hncfgw", h)
        h = hh.split("class=\"hncfgw\">", 1)[1] + h   # rows only: the fold, then the list
        cm = d["common"]   # R4: user/plugin rows are counted and drawn apart; the plugin server keeps its reason in the list, unstepped
        self.assertEqual((cm["bad"], cm["check"], vc["bad"], vc["check"]), (2, 3, 1, 3))
        shared = h.split('<tr class="tvwr" data-tid="mcp:000000000007" tabindex=0>', 1)[1].split("</tr>", 2)[1]
        self.assertIn('<span class="hnvdr hnvd-bad">', shared)
        self.assertIn("모든 프로젝트", shared)
        self.assertNotIn("data-hnvd", shared)
        self.assertEqual(hh.count("<div class=hncomr>"), cm["bad"] + cm["check"])
        self.assertLess(hh.index("class=hnvdl>"), hh.index("훅 흐름"))
        self.assertIn('data-hnvdgo=bad title="다음 항목으로 이동">문제 <b>%d</b>' % vc["bad"], h)
        self.assertIn('data-hnvdgo=check', h)
        self.assertIn("정상 %d" % vc["ok"], h)
        self.assertEqual(h.count('data-hnvdl=bad'), vc["bad"])
        self.assertEqual(h.count('data-hnvdl=check'), vc["check"])
        self.assertEqual(h.count("class=\"hnvdr"), vc["bad"] + vc["check"] + 1)   # + the shared server's reason in the list
        for t in ("스크립트 파일이 없음", "matcher «Edit|Write»", "settings.json, .claude/settings.json", "Stop 에서 최대 90초",
                  "큰 규칙 파일 (51400자)","파이프라인 &lt;x&gt; · 배포", "연결 실패 기록이 마지막"):
            self.assertIn(t, h)
        self.assertNotIn("<x>", h)
        self.assertNotIn("<bad>", h)
        self.assertNotIn("connection refused</span>", h)   # err stays in the status tooltip, not the reason line
        e = _js("LANG = 'en'; console.log(JSON.stringify(%s.map(v => hnVdTxt(v))))"
                % json.dumps([{"lvl": "check", "why": w, "vp": {"days": 3, "matcher": "m", "srcs": ["a"], "ev": "Stop", "timeout": 60,
                                                                  "bytes": 9, "pipe": "p", "stage": "s", "avg": 1, "runs": 2, "k": 2}}
                              for w in ("hook_missing", "mcp_fail", "ref_missing", "idle", "dup", "slow_block", "rule_big",
                                        "slow", "no_effect", "zz")]))
        for t in e:
            self.assertFalse(any("가" <= c <= "힣" for c in t), t)   # every reason has English
        with open(os.path.join(ROOT, "web", "js", "06-i18n-x.js"), encoding="utf-8") as f:
            x = f.read()
        for k in ("점검 결과", "다음 항목으로 이동"):
            self.assertIn(": '%s'" % k, x)   # I18N.ko value

    def test_results_empty_state(self):
        r = _js("console.log(JSON.stringify([hnRes([]), hnRes(undefined)]))")
        for h in r:
            self.assertIn("아직 기록이 없습니다 — scripts/check.sh 를 실행하면 쌓입니다", h)
            self.assertNotIn("hnrun", h)
        with open(os.path.join(ROOT, "web", "js", "06-i18n-x.js"), encoding="utf-8") as f:
            x = f.read()
        for k in ("결과", "구성 지도", "변경 있음", "아직 기록이 없습니다 — scripts/check.sh 를 실행하면 쌓입니다"):
            self.assertIn(": '%s'" % k, x)   # I18N.ko value

    def test_results_fail_row_escaped(self):
        ev = [{"v": 1, "kind": "check", "ts": 1790000000, "mode": "fast", "repo": "/w/a", "head": "abcdef1234567", "dirty": True, "rc": 1,
               "steps": [{"name": "tests", "rc": 1, "n": 912, "failed": 3, "secs": 41.2}, {"name": "<b>x</b>", "rc": 0, "secs": 0.42}],
               "screen": [{"w": 900, "lang": "ko", "ok": False, "diff": 17}]},
              {"ts": 1789990000, "mode": "full", "head": "0123", "rc": 0, "steps": []}]
        h = _js("console.log(JSON.stringify(hnRes(%s)))" % json.dumps(ev))
        self.assertIn("tests rc=1 · 실패 3/912 · 41s", h)
        self.assertIn("&lt;b&gt;x&lt;/b&gt; rc=0 · 0.4s", h)
        self.assertNotIn("<b>x", h)
        self.assertIn("900 ko ", h)
        self.assertIn("(diff 17)", h)
        self.assertIn("변경 있음", h)
        self.assertIn(">abcdef12<", h)
        self.assertEqual(h.count('class="hnrun hnng"'), 1)
        self.assertLess(h.index("FAIL"), h.index("PASS"))   # newest first, server order kept

    def test_step_without_count_shows_no_zero_ratio(self):
        h = _js("console.log(JSON.stringify([hnStep({name:'page',rc:0,n:0,failed:0,secs:1}), hnStep({name:'bash-n',rc:1,n:0,failed:1,secs:0})]))")
        self.assertNotIn("실패", h[0])
        self.assertIn("실패 1/0", h[1])

    # Pinned report shape (#27 server contract: /api/harness `report` + `guards`).
    _REPORT = {"counts": {"caught": 5, "held": 3, "again": 2, "reverted": 1, "checked": 4, "gone": 1},
               "incidents": [{"cp": "fast", "mode": "fast", "fail": {"ts": 1790000000, "head": "aaaa1111ffff", "dirty": False, "rc": 1, "failed": 3},
                              "pass": {"ts": 1790000600, "head": "bbbb2222eeee", "dirty": True}, "commits": 2,
                              "flipped": ["tests"], "still": ["<img onerror=1>"], "state": "held", "at": 0},
                             {"cp": "full", "mode": "full", "fail": {"ts": 1790001000, "head": "cccc3333dddd", "dirty": False, "rc": 2, "failed": None},
                              "pass": {"ts": 1790001600, "head": "\"><x>", "dirty": False}, "commits": 1,
                              "flipped": [], "still": [], "state": "evil\" onclick=1", "at": 0}],
               "checkpoints": {"fast": {"runs": 7, "caught": 1}, "full": {"runs": 4, "caught": 0}, "other": {"runs": 0, "caught": 0}},
               "since": 1789990000}
    _GUARDS = {"runs": 9, "deny": 2, "unknown": 1, "codes": {"jump": 2, "<x>": 1}}

    def _rep(self, pre=""):
        d = json.dumps({"report": self._REPORT, "guards": self._GUARDS})
        return _js(pre + " console.log(JSON.stringify(hnReport(%s)))" % d)

    def test_r1_tiles_equal_counts(self):
        h = self._rep()
        tiles = h.split("class=hnrept>", 1)[1].split("class=hnrepg", 1)[0]
        # R2: «Broke again» = again + reverted, no Reverted tile. R4 (de-template): one sentence «label n», red only on a non-zero «Broke again»
        self.assertEqual(re.findall(_TILE, tiles), [("caught", "", "5"), ("held", "", "3"), ("again", ' class="stat-w is-fail"', "3")])   # no bug-fix pipeline: no person tile
        self.assertIn("5건 중 4건 확인 · 1건은 브랜치 이력에서 빠짐", tiles)   # checked != caught said out loud; gone folds into the note
        self.assertRegex(tiles, 'data-hntile=again aria-pressed=false title="이후 다시 실패했거나 고친 커밋이 되돌려짐\n게이트 실행 [0-9: -]+ 이후\n누르면 이 카드만 보입니다"')
        self.assertIn("<span class=hntip aria-hidden=true>?</span>", tiles)   # tip moved to the button title
        old = _js("console.log(JSON.stringify(hnReport({report: {counts: {caught: 1, held: 1, reverted: 0}}})))")
        self.assertRegex(old, r'hnrepn-again"[^>]*><span>.*?</span> <b>0</b>')   # older server without counts.again; zero is not red
        same = _js("console.log(JSON.stringify(hnReport({report: {counts: {caught: 2, held: 2, reverted: 0, checked: 2}}})))")
        self.assertNotIn("hnrepk", same)

    def test_r2_incident_card_order_and_evidence(self):
        h = self._rep()
        cards = h.split("class=hnrepc>", 1)[1]
        self.assertLess(cards.index(">cccc3333<"), cards.index(">aaaa1111<"))   # newest first
        a = cards[cards.index('data-hncpc=fast'):]
        a = a[:a.index("</div>")]
        seq = [">aaaa1111<", "FAIL", "종료 코드 1 · 실패 3", "커밋 2개", ">bbbb2222<", "PASS", 'class="hntrs hntrs-ok stat-w is-ok">유지<']
        idx = [a.index(t) for t in seq]
        self.assertEqual(idx, sorted(idx))
        self.assertIn("변경 있음", a)
        self.assertIn("tests FAIL→PASS", a)
        self.assertIn("종료 코드 2<", h)   # no failure count -> exit code only
        for bad in ("<img", "<x>", "onclick=1\""):
            self.assertNotIn(bad, h)
        self.assertIn('<b class="hntrs stat-w is-idle">evil&quot; onclick=1</b>', h)   # unknown state: muted text only, no state class
        self.assertEqual(h.count("hntrs-"), 1)

    def test_r3_quiet_cards(self):
        h = self._rep()
        self.assertIn('class="hnrun hnquiet" data-hncpc=full', h)
        self.assertIn("4회 실행, 잡은 것 0", h)
        self.assertNotIn("data-hncpc=fast><span class=hnrh><b>", h)   # fast caught something: no quiet card
        self.assertNotIn("data-hncpc=other", h)                         # never ran: no card
        hk = h[h.index("data-hncpc=hooks"):]
        self.assertIn("9회 실행, 2회 차단", hk)
        self.assertIn("단계 건너뛰기 ×2", hk)
        self.assertIn("알 수 없음 1", hk)
        self.assertNotIn("&lt;x&gt;", hk)   # unknown deny code is never shown raw

    def test_r4_strip_and_click_filter(self):
        h = self._rep()
        strip = h.split("class=hnrepg", 1)[1].split("class=hnrepc>", 1)[0]
        self.assertEqual(re.findall(r"data-hncp=(\w+)", strip), ["hooks", "fast", "full"])
        for t in ("수정 전", "수정 직후", "커밋 전", "check --fast", "check --full", "차단 2", "잡음 1", "잡음 0", "aria-pressed=false"):
            self.assertIn(t, strip)
        d = json.dumps({"report": self._REPORT, "guards": self._GUARDS})
        click = ("LST.click.forEach(f => f({target: {closest: s => s === '.hnw [data-hncp]' ? {dataset: {hncp: %s}} : null}}));")
        r = _js_doc(click % "'full'" + " const a = [HN.cp, PAINTS, hnReport(%s)];" % d + click % "'full'" + " const b = HN.cp;"
                    + click % "'x\"'" + " console.log(JSON.stringify({a: a, b: b, c: HN.cp, foc: FOC, qs: QS, u: URLS}))")
        self.assertEqual(r["a"][:2], ["full", 1])
        f = r["a"][2]
        self.assertIn("data-hncp=full aria-pressed=true", f)
        self.assertEqual(re.findall(r"data-hncpc=(\w+)", f), ["full", "full"])   # incident + quiet card of that checkpoint only
        self.assertEqual(r["b"], "")   # same button again clears the filter
        self.assertEqual(r["c"], "")   # unknown key never becomes a filter
        self.assertEqual(r["foc"][0], {"preventScroll": True})
        self.assertEqual(r["qs"][0], '.hnw [data-hncp="full"]')
        self.assertEqual(r["u"], [])   # no fetch

    # Tile filter fixture: one incident per state; «Broke again» = again 2 + reverted 1 = the broke/refixed/reverted cards.
    _INC = {"counts": {"caught": 5, "held": 1, "again": 2, "reverted": 1},
            "incidents": [{"cp": "fast", "mode": "fast", "fail": {"ts": 100 + i * 10, "head": "a%07d" % i, "rc": 1},
                           "pass": {"ts": 105 + i * 10, "head": "b%07d" % i}, "state": s}
                          for i, s in enumerate(["held", "broke", "refixed", "reverted", "unchecked"])],
            "checkpoints": {"fast": {"runs": 9, "caught": 5}, "full": {"runs": 4, "caught": 0}}}

    @staticmethod
    def _click(attr, key):
        return "LST.click.forEach(f => f({target: {closest: s => s === '.hnw [data-%s]' ? {dataset: {%s: %s}} : null}}));" % (attr, attr, json.dumps(key))

    @staticmethod
    def _cards(h):
        return h.split("class=hnrepc>", 1)[1]

    def test_tiles_are_toggle_buttons(self):
        rep = dict(self._INC, person={"pipes": ["p"], "runs": 1, "cards": [{"name": "p"}]})
        stub = "function hnPerson(R, cp){ return (R.p.cards || []).map(() => '<div class=\"hnrun hnperson\" data-hncpc=person></div>').join(''); }"
        r = _js_doc(stub + " const D = %s; const h0 = hnReport(D);" % json.dumps({"report": rep, "guards": {"runs": 0}})
                    + self._click("hntile", "again") + " const a = [HN.tile, PAINTS, URLS.slice(), hnReport(D)];"
                    + self._click("hntile", "held") + " const b = hnReport(D);"
                    + self._click("hntile", "person") + " const c = hnReport(D); HN.tile = '';"
                    + self._click("hntile", 'x"') + " console.log(JSON.stringify({h0: h0, a: a, b: b, c: c, x: HN.tile, qs: QS, foc: FOC}))")
        tiles = r["h0"].split("class=hnrept>", 1)[1].split("class=hnrepg", 1)[0]
        self.assertEqual(re.findall(r'<button type=button class="hnrepn hnrepn-(\w+)" data-hntile=(\w+) aria-pressed=false', tiles),
                         [(k, k) for k in ("caught", "held", "again", "person")])
        self.assertNotIn("tabindex=0", tiles)   # no focus stop nested inside a button
        self.assertEqual(r["a"][:3], ["again", 1, []])   # repaint only, no fetch
        a = r["a"][3]
        self.assertIn('class="hnrepn hnrepn-again on" data-hntile=again aria-pressed=true', a)
        self.assertRegex(a, r'data-hntile=again aria-pressed=true[^>]*><span>.*?</span> <b class="stat-w is-fail">3</b>')
        ca = self._cards(a)
        self.assertEqual(ca.count('class="hnrun hninc'), 3)   # same number as the tile
        for i, on in enumerate((False, True, True, True, False)):   # held, broke, refixed, reverted, unchecked
            self.assertEqual(">a%07d<" % i in ca, on)
        cb = self._cards(r["b"])
        self.assertEqual(cb.count('class="hnrun hninc'), 1)
        self.assertIn(">a0000000<", cb)
        self.assertEqual(re.findall(r"data-hncpc=(\w+)", self._cards(r["c"])), ["person"])
        self.assertEqual(r["x"], "")   # unknown key never becomes a filter
        self.assertIn('.hnw [data-hntile="again"]', r["qs"])
        self.assertNotIn('.hnw [data-hntile="x""]', r["qs"])
        self.assertEqual(r["foc"][0], {"preventScroll": True})

    def test_again_cards_red(self):
        states = ["broke", "refixed", "reverted", "held", "unchecked"]
        out = _js("console.log(JSON.stringify(%s.map(s => hnInc({state: s, fail: {}, pass: {}}))))" % json.dumps(states))
        self.assertEqual(['class="hnrun hninc hnng"' in h for h in out], [True, True, True, False, False])
        # R4: the verdict is a coloured word (.stat-w.is-*), not a red side stripe
        self.assertEqual([re.search(r'class="hntrs hntrs-\w+ stat-w is-(\w+)"', h).group(1) for h in out], ["fail", "info", "fail", "ok", "idle"])
        with open(os.path.join(ROOT, "web", "css", "41b-harness.css"), encoding="utf-8") as f:
            css = f.read()
        on = re.search(r"\.hnrepn\.on\{([^}]*)\}", css)
        self.assertIsNotNone(on)
        self.assertNotIn("border", on.group(1))
        self.assertNotIn("box-shadow", on.group(1))   # R4: pressed = underline, no box
        for sel in (r"\.hnrun\.hnng\{", r"\.hnrepn-again\{"):
            self.assertIsNone(re.search(sel, css))   # R5: stripe colour rules are gone

    def test_tile_and_strip_exclusive(self):
        t, c = (lambda k: self._click("hntile", k)), (lambda k: self._click("hncp", k))
        r = _js_doc("const D = %s; const S = []; const snap = () => S.push({t: HN.tile, cp: HN.cp, h: hnReport(D)}); snap();"
                    % json.dumps({"report": dict(self._INC, person={"pipes": ["p"]}), "guards": {"runs": 0}})
                    + t("again") + t("again") + " snap();" + t("again") + c("full") + " snap();" + t("held") + " snap();"
                    + t("person") + " snap(); console.log(JSON.stringify(S))")
        self.assertEqual([(s["t"], s["cp"]) for s in r], [("", ""), ("", ""), ("", "full"), ("held", ""), ("person", "")])
        self.assertEqual(self._cards(r[1]["h"]), self._cards(r[0]["h"]))   # pressed twice: every card back
        self.assertIn("hnquiet", self._cards(r[1]["h"]))
        for s in r:
            self.assertLessEqual(s["h"].count("aria-pressed=true"), 1)
        self.assertIn("data-hncp=full aria-pressed=true", r[2]["h"])
        self.assertIn("data-hntile=held aria-pressed=true", r[3]["h"])
        self.assertIn("data-hntile=person aria-pressed=true", r[4]["h"])
        self.assertIn("이 상태의 카드가 없습니다", self._cards(r[4]["h"]))   # empty tile: note, tile stays pressed

    def test_r5_no_flow_strip_and_folds_closed(self):
        data = {"ok": True, "events": [], "rules": [], "agents": [], "evidence": [], "report": self._REPORT, "guards": self._GUARDS,
                "flow": [{"id": "r", "nodes": [{"k": "req"}]}]}
        pre = "HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; HN.plats = ['cc'];" % json.dumps(data)
        a, fl, urls = _js(pre + " console.log(JSON.stringify([hnHtml(), typeof hnFlow, URLS]))")
        for gone in ("hnfrow", "data-hnfn", "data-hnfr", "hntr>"):
            self.assertNotIn(gone, a)
        self.assertEqual(fl, "undefined")
        self.assertIn('<details class="hnmore hnruns" data-hnmore=runs><summary><div class=brh2><b>게이트 실행 기록</b>', a)
        self.assertLess(a.index("class=hnrep>"), a.index("hnruns"))
        self.assertEqual(urls, [])   # report rides the cached /api/harness body
        for p in (("web", "js", "47c-harness-flow.js"), ("web", "css", "41c-harness-flow.css")):
            self.assertFalse(os.path.exists(os.path.join(ROOT, *p)))

    def test_empty_state(self):
        for d in ("{}", "{report: null, guards: 'x'}", "{report: {counts: {}, incidents: [], checkpoints: {}}, guards: {runs: 0}}"):
            h = _js("console.log(JSON.stringify(hnReport(%s)))" % d)
            self.assertEqual(re.findall(r"<b>(\d+)</b>", h.split("class=hnrepg", 1)[0]), ["0", "0", "0"])   # caught · held · broke again
            self.assertIn("아직 게이트 기록이 없습니다 — scripts/check.sh 를 실행하면 쌓입니다", h)
            self.assertEqual(h.count("실행 0"), 3)
            self.assertNotIn("data-hncp=other", h)
            self.assertNotIn("hnrun", h)

    def test_mode_and_hash_not_translated(self):
        inc = {"cp": "fast", "mode": "Run", "fail": {"ts": 1, "head": "Delete", "rc": 1}, "pass": {"ts": 2, "head": "Run"}, "state": "held"}
        h = _js("console.log(JSON.stringify(hnReport({report: {incidents: [%s]}})))" % json.dumps(inc))
        self.assertIn("<em class=hnsc>Run</em>", h)
        self.assertIn(">Delete</code>", h)
        self.assertIn(">Run</code>", h)
        e = _js("LANG = 'en'; console.log(JSON.stringify(hnReport(%s)))" % json.dumps({"report": self._REPORT, "guards": self._GUARDS}))
        self.assertFalse(any("가" <= c <= "힣" for c in e))

    def test_stale_filter_ignored(self):
        # C1: «Other gates» picked in project A; project B has no other-gate runs -> button hidden, cards unfiltered.
        h = self._rep("HN.cp = 'other';")
        self.assertNotIn("data-hncp=other", h)
        self.assertNotIn("이 지점의 기록이 없습니다", h)
        self.assertEqual(sorted(set(re.findall(r"data-hncpc=(\w+)", h))), ["fast", "full", "hooks"])
        self.assertNotIn("aria-pressed=true", h)

    def test_older_catches_line(self):
        # C2: caught counts every pair, listed only the shown newest ones; a missing `listed` means caught (older server).
        rep = json.loads(json.dumps(self._REPORT))
        rep["checkpoints"]["full"] = {"runs": 9, "caught": 4, "listed": 1}
        rep["checkpoints"]["fast"] = {"runs": 7, "caught": 1}
        rep["incidents"][0]["fail"]["failed"] = None
        d = json.dumps({"report": rep, "guards": self._GUARDS})
        full, fast = _js("HN.cp = 'full'; const a = hnReport(%s); HN.cp = 'fast'; console.log(JSON.stringify([a, hnReport(%s)]))" % (d, d))
        self.assertIn("이전에 잡은 3건은 목록에 없음", full)
        self.assertNotIn("이 지점의 기록이 없습니다", full)
        self.assertNotIn("목록에 없음", fast)
        self.assertIn("종료 코드 1<", fast)   # failed null -> exit code only
        self.assertNotIn("실패 None", fast)

    def test_singular_counts(self):
        rep = {"incidents": [{"cp": "full", "mode": "full", "fail": {"ts": 1, "head": "a", "rc": 1}, "pass": {"ts": 2, "head": "b"}, "commits": 1, "state": "held"}],
               "checkpoints": {"full": {"runs": 1, "caught": 2, "listed": 1}, "fast": {"runs": 1, "caught": 0}}}
        d = json.dumps({"report": rep, "guards": {"runs": 1, "deny": 0}})
        h = _js("LANG = 'en'; HN.cp = 'full'; const a = hnReport(%s); HN.cp = ''; console.log(JSON.stringify(a + hnReport(%s)))" % (d, d))
        for t in ("ran 1 time, caught 0", "ran 1 time, blocked 0", '\nran 1 time"', "the full gate (tests, screen check)", '<em class=hnsc title="scripts/check.sh --full:', "1 commit<", "1 older catch, not listed"):
            self.assertIn(t, h)
        self.assertNotIn("1 times", h)
        self.assertNotIn("1 commits", h)

    def test_strip_wraps_at_900(self):
        with open(os.path.join(ROOT, "web", "css", "41b-harness.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn(".hnrepg{display:flex;flex-wrap:wrap", css)
        self.assertIn(".hnrept{display:flex;flex-wrap:wrap", css)
        rep = css.split("/* Gate report (#27)", 1)[1].split(".hnruns>summary{", 1)[0]
        self.assertNotIn("overflow-x", rep)
        self.assertNotIn("opacity:", rep)

    def test_lives_in_pipeline_tab(self):
        with open(os.path.join(ROOT, "web", "js", "46-tokens-tab.js"), encoding="utf-8") as f:
            tk = f.read()
        with open(os.path.join(ROOT, "web", "js", "48-pipeline.js"), encoding="utf-8") as f:
            pl = f.read()
        self.assertNotIn("TKVIEW", tk)   # Tools/Connections moved to the pipeline tab
        self.assertIn("const PLVIEWS = ['pipe', 'harness'];", pl)   # R3: Tools/Session tools moved to their own tab (47a)
        self.assertNotIn("paintHarness", tk)
        self.assertIn("data-plv", pl)
        self.assertIn("FEATS.harness === false", pl)   # toggle hidden when the feature is off

    _VIEW = {"ok": True, "events": [{"ev": "Stop", "hooks": [{"cmd": "c.sh", "n": 3}]}], "rules": [], "agents": [], "mcps": [], "skills": [],
             "counts": {"skill": 1}, "evidence": [], "verdict": {"bad": 2, "check": 1, "ok": 5}}

    def _view(self, js):
        pre = "HN.data[hnKey('/w/a')] = %s; HN.at[hnKey('/w/a')] = NOW; HN.plats = ['cc', 'cx'];" % json.dumps(dict(self._VIEW, report=self._REPORT, guards=self._GUARDS))
        return _js(pre + js)

    def test_r3_config_map_fold_in_harness(self):
        h, alone = self._view(" console.log(JSON.stringify([hnHtml(), hnCfgHtml(PLS.proj)]))")
        self.assertEqual(h.count("class=\"hncfgw\">"), 1)   # one fold, no second .hnw inside the report
        self.assertEqual(h.count("hnw"), 1)
        self.assertEqual(h.count("<details class=hncfg"), 1)
        self.assertEqual(h.count("class=hnplat"), 1)   # one platform switch, one check line
        self.assertEqual(h.count("class=hnvdl>"), 1)
        for t in ("구성 지도", "data-hnflow", "규칙 파일", "에이전트 ↔ 파이프라인"):
            self.assertIn(t, h)
        fold = h.split("class=\"hncfgw\">", 1)[1].split("<details class=\"hnmore hnread\"", 1)[0]
        same = alone.split("</summary>", 1)[1]   # stand-alone body minus its own switch + check line
        same = same.split("class=hnvdl>", 1)[1].split("</div>", 1)[1]
        self.assertEqual(fold.split("</summary>", 1)[1], same)   # same rows as the stand-alone map
        self.assertLess(h.index("data-hnplat"), h.index("class=hnrep>"))   # platform switch stays on top
        self.assertLess(h.index("class=hnrep>"), h.index("class=hnvdl>"))   # report → check line → Config map → «How to read this» → «Gate runs»
        self.assertLess(h.index("class=hnvdl>"), h.index("class=\"hncfgw\">"))
        self.assertLess(h.index("class=\"hncfgw\">"), h.index("hnread"))
        self.assertLess(h.index("hnread"), h.index("hnruns"))

    def test_r3_shown_covers_tools_tab(self):
        r = _js(" var TLVIEW = 'tools'; const a = hnShown(); mainView = 'tools'; const b = hnShown(); TLVIEW = 'conn'; const c = hnShown();"
                " mainView = 'pipe'; PLVIEW = 'pipe'; console.log(JSON.stringify([a, b, c, hnShown()]))")
        self.assertEqual(r, [True, True, False, False])   # Harness, Tools tab list; not Session tools or Pipelines

    def test_r4_verdict_line_stays_in_report(self):
        h = self._view(" console.log(JSON.stringify(hnHtml()))")
        self.assertIn("data-hnvdgo=bad", h)
        self.assertIn("data-hnvdgo=check", h)
        self.assertLess(h.index("class=hnrep>"), h.index("class=hnvdl>"))
        self.assertLess(h.index("class=hnvdl>"), h.index("hnread"))
        none = self._view(" HN.data[hnKey('/w/a')].verdict = {bad: 0, check: 0, ok: 3}; console.log(JSON.stringify(hnHtml()))")
        self.assertNotIn("data-hnvdgo", none)

    def test_r1_how_to_read_fold(self):
        ko, ko2, en = self._view(" const a = hnHtml(); HN.fold.read = true; const b = hnHtml(); LANG = 'en'; HN.fold.read = false;"
                                 " console.log(JSON.stringify([a, b, hnHtml()]))")
        self.assertIn('<details class="hnmore hnread" data-hnmore=read><summary><div class=brh2><b>읽는 법</b>', ko)   # closed by default
        self.assertIn("data-hnmore=read open>", ko2)   # HN.fold keeps the choice across repaints
        rd = ko.split("data-hnmore=read>", 1)[1].split("</details>", 1)[0]
        self.assertEqual(rd.count("<li>"), 7)
        for t in ("잡아냄 (빨강→초록)", "유지됨", "다시 깨짐", "버그 수정 실행", "확인 안 됨 (커밋을 찾지 못함)", "지키는 곳", "사건 카드", "출고 전에 결함을 찾아 고친 것"):
            self.assertIn(t, rd)
        self.assertFalse(re.search(r"[A-Za-z]{4,}", re.sub(r"<[^>]*>|check --(fast|full)", "", rd)), rd)   # every line translated
        e = en.split("data-hnmore=read>", 1)[1].split("</details>", 1)[0]
        self.assertIn("How to read this", e)
        self.assertFalse(any("가" <= c <= "힣" for c in e))
        with open(os.path.join(ROOT, "web", "js", "06-i18n-x.js"), encoding="utf-8") as f:
            x = f.read()
        for k in ("How to read this", "Incident cards", "Pick a project in Pipelines"):
            self.assertIn("'%s':" % k, x)   # I18N.ko key


if __name__ == "__main__":
    unittest.main()
